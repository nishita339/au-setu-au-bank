"""Compliant AU Bank sitemap crawler with /old/ quarantine and branch-locator separation."""

import hashlib
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set, Tuple
from urllib.parse import urlparse, urlunparse

import requests
from bs4 import BeautifulSoup

from backend.config import settings
from backend.ingestion.parser import (
    extract_effective_date,
    html_to_structured_markdown,
    is_stale_year,
    parse_pdf_bytes_with_pymupdf,
)

QUARANTINE_PATH_PATTERNS = (
    "/old/",
    "/archive/",
    "/legacy/",
    "/sample-homepage",
)

BRANCH_LOCATOR_HOSTS = ("locate.au.bank.in",)
BRANCH_LOCATOR_PATHS = ("/branch-locator",)


@dataclass
class CrawlRuleSet:
    disallowed_paths: List[str]
    sitemaps: List[str]


def parse_robots_txt(robots_text: str, user_agent: str = "*") -> CrawlRuleSet:
    """Parse robots.txt directives prioritizing specific user-agent match over wildcard '*'."""
    sitemaps: List[str] = []
    specific_disallowed: List[str] = []
    wildcard_disallowed: List[str] = []
    has_specific_match = False
    current_mode = None  # "specific" | "wildcard" | None
    ua_lower = user_agent.lower()

    for raw_line in robots_text.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line or ":" not in line:
            continue
        key, val = [x.strip() for x in line.split(":", 1)]
        k_low = key.lower()
        if k_low == "sitemap":
            if val:
                sitemaps.append(val)
        elif k_low == "user-agent":
            val_low = val.lower()
            if val_low == "*":
                current_mode = "wildcard"
            elif val_low in ua_lower:
                current_mode = "specific"
                has_specific_match = True
            else:
                current_mode = None
        elif current_mode == "specific":
            if k_low == "disallow" and val:
                specific_disallowed.append(val)
            elif k_low == "allow" and val in specific_disallowed:
                specific_disallowed.remove(val)
        elif current_mode == "wildcard":
            if k_low == "disallow" and val:
                wildcard_disallowed.append(val)
            elif k_low == "allow" and val in wildcard_disallowed:
                wildcard_disallowed.remove(val)

    return CrawlRuleSet(
        disallowed_paths=specific_disallowed if has_specific_match else wildcard_disallowed,
        sitemaps=sitemaps,
    )


def canonicalize_url(url: str) -> str:
    """Normalize trailing slashes and drop tracking fragments."""
    parsed = urlparse(url.strip())
    path = re.sub(r"/+", "/", parsed.path or "/")
    if path != "/" and path.endswith("/") and not path.endswith(".pdf"):
        path = path.rstrip("/")
    return urlunparse((parsed.scheme.lower(), parsed.netloc.lower(), path, "", parsed.query, ""))


def classify_url_policy(url: str, disallowed_paths: Optional[List[str]] = None) -> Tuple[str, str]:
    """Classify URL into ('active' | 'quarantined' | 'branch_sql' | 'excluded', reason)."""
    low = url.lower()
    parsed = urlparse(low)

    if disallowed_paths:
        for rule in disallowed_paths:
            if rule == "/" or parsed.path.startswith(rule.lower()):
                return "excluded", f"robots.txt disallow ({rule})"

    if parsed.netloc in BRANCH_LOCATOR_HOSTS or any(p in parsed.path for p in BRANCH_LOCATOR_PATHS):
        return "branch_sql", "Paginated branch/ATM locator separated from policy vector index"

    if "?page=" in low or "&page=" in low:
        return "branch_sql", "Paginated directory URL routed out of policy vector index"

    for pat in QUARANTINE_PATH_PATTERNS:
        if pat in low:
            return "quarantined", f"Legacy archive path pattern matched ({pat})"

    return "active", ""


def extract_urls_from_sitemap_xml(xml_text: str) -> Tuple[List[str], List[str]]:
    """Return (child_sitemap_urls, page_urls) from a sitemap or sitemapindex XML."""
    root = ET.fromstring(xml_text.strip())
    ns = ""
    if root.tag.startswith("{"):
        ns = root.tag.split("}", 1)[0] + "}"

    child_sitemaps: List[str] = []
    page_urls: List[str] = []

    if root.tag.endswith("sitemapindex"):
        for sm in root.findall(f"{ns}sitemap"):
            loc = sm.find(f"{ns}loc")
            if loc is not None and loc.text:
                child_sitemaps.append(loc.text.strip())
    elif root.tag.endswith("urlset"):
        for u in root.findall(f"{ns}url"):
            loc = u.find(f"{ns}loc")
            if loc is not None and loc.text:
                page_urls.append(loc.text.strip())

    return child_sitemaps, page_urls


def sha256_text(content: bytes | str) -> str:
    data = content.encode("utf-8", errors="ignore") if isinstance(content, str) else content
    return hashlib.sha256(data).hexdigest()


class CompliantSitemapCrawler:
    """Authorized crawler honoring robots.txt, ETag/Last-Modified, and SHA-256 dedupe."""

    def __init__(self, user_agent: str = settings.user_agent, timeout: float = 8.0) -> None:
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": user_agent, "Accept": "text/html,application/pdf,application/xml"})
        self.timeout = timeout

    def discover_sitemap_urls(
        self,
        base_url: str = "https://www.au.bank.in",
        max_urls: int = 50,
    ) -> Dict[str, object]:
        robots_url = f"{base_url.rstrip('/')}/robots.txt"
        errors: List[str] = []
        rules = CrawlRuleSet(disallowed_paths=["/sample-homepage"], sitemaps=[f"{base_url.rstrip('/')}/sitemap-index.xml"])

        try:
            r = self.session.get(robots_url, timeout=self.timeout)
            if r.status_code == 200:
                rules = parse_robots_txt(r.text, self.session.headers["User-Agent"])
            else:
                errors.append(f"robots.txt returned HTTP {r.status_code}")
        except Exception as exc:
            errors.append(f"robots.txt fetch failed: {exc}")

        visited_sitemaps: Set[str] = set()
        queue: List[str] = [s for s in rules.sitemaps if "blog-sitemap" not in s.lower()]
        discovered: List[Dict[str, str]] = []
        seen_urls: Set[str] = set()
        pool_limit = max(max_urls * 50, 2500)

        while queue and len(discovered) < pool_limit:
            sm_url = queue.pop(0)
            if sm_url in visited_sitemaps or "blog-sitemap" in sm_url.lower():
                continue
            visited_sitemaps.add(sm_url)
            try:
                resp = self.session.get(sm_url, timeout=self.timeout)
                if resp.status_code != 200:
                    errors.append(f"Sitemap {sm_url} HTTP {resp.status_code}")
                    continue
                sub_sitemaps, page_urls = extract_urls_from_sitemap_xml(resp.text)
                for sm_sub in sub_sitemaps:
                    if "blog-sitemap" not in sm_sub.lower() and sm_sub not in visited_sitemaps:
                        queue.append(sm_sub)
                for raw_u in page_urls:
                    cu = canonicalize_url(raw_u)
                    if cu in seen_urls:
                        continue
                    seen_urls.add(cu)
                    status, reason = classify_url_policy(cu, rules.disallowed_paths)
                    discovered.append({"url": cu, "status": status, "reason": reason})
                    if len(discovered) >= pool_limit:
                        break
            except Exception as exc:
                errors.append(f"Sitemap {sm_url} error: {exc}")

        def _priority_score(item: Dict[str, str]) -> Tuple[int, str]:
            u = item["url"].lower()
            tier0 = (
                "/interest-rates/", "fixed-deposit-interest-rates", "savings-account-interest-rates",
                "credit-cards/", "zenith-plus", "digital-savings-account", "bsbda-savings-account",
                "regular-fixed-deposits", "home-loan", "video-banking", "au-0101-mobile-banking-app",
                "/support/contact-us", "regular-current-account", "schedule-of-charges",
            )
            tier1 = (
                "savings-account", "current-account", "fixed-deposit", "recurring-deposit",
                "credit-card", "debit-card", "interest-rate", "loan", "kyc", "au-0101",
            )
            if any(k in u for k in tier0):
                return (0, u)
            if any(k in u for k in tier1):
                return (1, u)
            return (2 if item["status"] == "active" else 3, u)

        prioritized = sorted(discovered, key=_priority_score)[:max_urls]

        return {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "discovered_count": len(prioritized),
            "urls": prioritized,
            "errors": errors,
        }

    def fetch_and_parse_urls(
        self,
        url_entries: List[Dict[str, str]] | List[str],
        known_metadata: Optional[Dict[str, Dict[str, str]]] = None,
        max_fetch: int = 25,
    ) -> Dict[str, Any]:
        """
        Fetch discovered URLs cleanly with 301/302 canonical resolution, conditional
        ETag/Last-Modified checks, SHA-256 deduplication, HTML/PDF structure extraction,
        and /old/ quarantine + branch_sql separation.
        """
        known = known_metadata or {}
        documents: List[Dict[str, Any]] = []
        errors: List[str] = []
        skipped_unchanged = 0
        skipped_excluded = 0
        seen_hashes: Set[str] = set()

        for entry in url_entries[:max_fetch]:
            raw_url = entry["url"] if isinstance(entry, dict) else entry
            policy_status = entry.get("status") if isinstance(entry, dict) else None
            policy_reason = entry.get("reason", "") if isinstance(entry, dict) else ""

            cu = canonicalize_url(raw_url)
            if not policy_status:
                policy_status, policy_reason = classify_url_policy(cu)
            if policy_status == "excluded":
                skipped_excluded += 1
                continue

            req_headers: Dict[str, str] = {}
            prev = known.get(cu) or {}
            if prev.get("etag"):
                req_headers["If-None-Match"] = prev["etag"]
            if prev.get("last_modified"):
                req_headers["If-Modified-Since"] = prev["last_modified"]

            try:
                resp = self.session.get(cu, headers=req_headers, timeout=self.timeout, allow_redirects=True)
            except Exception as exc:
                errors.append(f"Fetch failed for {cu}: {exc}")
                continue

            if resp.status_code == 304:
                skipped_unchanged += 1
                continue
            if resp.status_code >= 400:
                errors.append(f"HTTP {resp.status_code} for {cu}")
                continue

            final_url = canonicalize_url(resp.url or cu)
            final_status, final_reason = classify_url_policy(final_url)
            if final_status == "excluded":
                skipped_excluded += 1
                continue

            ctype = (resp.headers.get("Content-Type") or "").lower()
            is_pdf = "application/pdf" in ctype or final_url.lower().endswith(".pdf")

            if is_pdf:
                doc_type = "pdf"
                markdown = parse_pdf_bytes_with_pymupdf(resp.content)
                title = _title_from_url(final_url)
                canonical_url = final_url
            else:
                doc_type = "branch_locator" if final_status == "branch_sql" else "html"
                html_text = resp.text or ""
                canonical_url = _extract_html_canonical(html_text) or final_url
                title = _extract_html_title(html_text, canonical_url)
                markdown = html_to_structured_markdown(html_text)

            if not markdown.strip():
                errors.append(f"Empty extracted content for {final_url}")
                continue

            content_hash = sha256_text(markdown)
            if prev.get("content_hash") == content_hash or content_hash in seen_hashes:
                skipped_unchanged += 1
                continue
            seen_hashes.add(content_hash)

            effective_date = extract_effective_date(markdown, canonical_url)
            status = final_status
            reason = final_reason or policy_reason
            if status == "active" and is_stale_year(effective_date):
                status = "quarantined"
                reason = f"Stale effective date ({effective_date}) quarantined in favor of active schedule"

            doc_id = "crawl_" + sha256_text(canonical_url)[:12]
            documents.append(
                {
                    "doc_id": doc_id,
                    "url": final_url,
                    "canonical_url": canonical_url,
                    "title": title,
                    "doc_type": doc_type,
                    "status": status,
                    "quarantine_reason": reason,
                    "effective_date": effective_date,
                    "markdown": markdown,
                    "content_hash": content_hash,
                    "etag": resp.headers.get("ETag", ""),
                    "last_modified": resp.headers.get("Last-Modified", ""),
                    "city": _extract_city_hint(canonical_url, markdown) if status == "branch_sql" else "",
                }
            )

        return {
            "fetched_at": datetime.now(timezone.utc).isoformat(),
            "fetched_count": len(documents),
            "skipped_unchanged": skipped_unchanged,
            "skipped_excluded": skipped_excluded,
            "documents": documents,
            "errors": errors,
        }


def _extract_html_canonical(html_text: str) -> Optional[str]:
    try:
        soup = BeautifulSoup(html_text, "html.parser")
        link = soup.find("link", attrs={"rel": lambda v: v and "canonical" in [x.lower() for x in (v if isinstance(v, list) else [v])]})
        if link and link.get("href"):
            href = link["href"].strip()
            if href.startswith("http"):
                return canonicalize_url(href)
    except Exception:
        pass
    return None


def _extract_html_title(html_text: str, fallback_url: str) -> str:
    try:
        soup = BeautifulSoup(html_text, "html.parser")
        if soup.title and soup.title.string:
            return re.sub(r"\s+", " ", soup.title.string).strip()
        h1 = soup.find("h1")
        if h1:
            return re.sub(r"\s+", " ", h1.get_text(" ", strip=True)).strip()
    except Exception:
        pass
    return _title_from_url(fallback_url)


def _title_from_url(url: str) -> str:
    slug = urlparse(url).path.rstrip("/").split("/")[-1]
    slug = re.sub(r"\.(pdf|html?)$", "", slug, flags=re.IGNORECASE)
    slug = slug.replace("-", " ").replace("_", " ").strip()
    return slug.title() if slug else "AU Bank Document"


def _extract_city_hint(url: str, markdown: str) -> str:
    m = re.search(r"/(jaipur|mumbai|delhi|bengaluru|ahmedabad|kota|udaipur|jodhpur|pune)\b", url, re.I)
    if m:
        return m.group(1).title()
    for city in ("Jaipur", "Mumbai", "Delhi", "Kota", "Udaipur", "Jodhpur", "Ahmedabad", "Bengaluru"):
        if city.lower() in markdown.lower():
            return city
    return "India"
