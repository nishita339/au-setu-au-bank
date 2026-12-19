"""Structure-aware HTML/PDF parser with Parent-Child table serialization."""

import hashlib
import re
from typing import List, Optional, Tuple

from bs4 import BeautifulSoup

from backend.models import ChildChunk, ParentSection

EFFECTIVE_DATE_PATTERNS = [
    r"(?:w\.e\.f\.?|effective\s+(?:from)?|last\s+updated(?:\s+on)?)\s*[:\-]?\s*([0-9]{1,2}(?:st|nd|rd|th)?\s+[A-Za-z]{3,9}[',]?\s*20[0-9]{2}|[0-9]{1,2}(?:st|nd|rd|th)?\s+[A-Za-z]{3,9}['’][0-9]{2})",
    r"(?:w\.e\.f\.?|effective\s+(?:from)?|last\s+updated)\s*[:\-]?\s*([A-Za-z]{3,9}\s+[0-9]{1,2},?\s+20[0-9]{2})",
]


def extract_effective_date(text: str, url: str = "") -> Optional[str]:
    """Extract w.e.f. or Last-Updated date from document text or URL."""
    for pat in EFFECTIVE_DATE_PATTERNS:
        m = re.search(pat, text, flags=re.IGNORECASE)
        if m:
            return m.group(1).strip()
    ym = re.search(r"(201[0-9]|202[0-9])", url)
    return ym.group(1) if ym else None


def is_stale_year(effective_date: Optional[str], cutoff_year: int = 2024) -> bool:
    """Flag documents whose effective year is older than cutoff_year (e.g. 2017/2019 PDFs)."""
    if not effective_date:
        return False
    m = re.search(r"(20[0-9]{2})", effective_date)
    if m:
        return int(m.group(1)) < cutoff_year
    m_short = re.search(r"['’]([0-9]{2})\b", effective_date)
    if m_short:
        return (2000 + int(m_short.group(1))) < cutoff_year
    return False


def parse_pdf_bytes_with_pymupdf(pdf_bytes: bytes) -> str:
    """Extract text page-by-page using PyMuPDF (or Docling if configured)."""
    try:
        import pymupdf

        doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
        pages = []
        for idx, page in enumerate(doc, 1):
            pages.append(f"[Page {idx}]\n{page.get_text('text')}")
        return "\n\n".join(pages)
    except Exception:
        return ""


def parse_markdown_tables_and_sections(
    doc_id: str,
    url: str,
    title: str,
    markdown_text: str,
    effective_date: Optional[str],
    status: str = "active",
) -> Tuple[List[ParentSection], List[ChildChunk]]:
    """
    Split structured Markdown (including Pipe tables + Footnotes) into ParentSections
    and self-contained row-level ChildChunks that preserve column headers & footnotes.
    """
    parents: List[ParentSection] = []
    children: List[ChildChunk] = []

    blocks = re.split(r"\n(?=#{1,3}\s)", markdown_text.strip())
    for b_idx, block in enumerate(blocks):
        lines = [ln.rstrip() for ln in block.strip().splitlines() if ln.strip()]
        if not lines:
            continue
        heading = lines[0].lstrip("#").strip() if lines[0].startswith("#") else title
        body_lines = lines[1:] if lines[0].startswith("#") else lines
        if not body_lines:
            continue

        footnotes = "\n".join(
            ln
            for ln in body_lines
            if not ln.strip().startswith("|")
            and (ln.lower().startswith("note:") or ln.startswith("*") or "gst" in ln.lower())
        )

        table_lines = [ln for ln in body_lines if ln.strip().startswith("|") and ln.strip().endswith("|")]
        is_table = len(table_lines) >= 3

        parent_id = f"{doc_id}_p{b_idx}"
        full_text = f"{title} — {heading}\nEffective: {effective_date or 'Unspecified'}\n" + "\n".join(body_lines)
        parents.append(
            ParentSection(
                parent_id=parent_id,
                doc_id=doc_id,
                url=url,
                title=title,
                section_heading=heading,
                effective_date=effective_date,
                full_text=full_text,
                footnotes=footnotes,
                is_table=is_table,
            )
        )

        if is_table:
            headers = [h.strip() for h in table_lines[0].strip("|").split("|")]
            data_rows = [
                r for r in table_lines[2:] if not re.fullmatch(r"[\s|:\-]+", r)
            ]
            for r_idx, row_ln in enumerate(data_rows):
                cols = [c.strip() for c in row_ln.strip("|").split("|")]
                paired = "; ".join(
                    f"{headers[i]}: {cols[i]}"
                    for i in range(min(len(headers), len(cols)))
                    if cols[i]
                )
                child_txt = (
                    f"Document: {title} | Section: {heading} | Effective: {effective_date or 'Current'}\n"
                    f"{paired}"
                )
                if footnotes:
                    child_txt += f"\nFootnotes: {footnotes}"
                cid = hashlib.md5(f"{parent_id}_row_{r_idx}".encode()).hexdigest()[:12]
                children.append(
                    ChildChunk(
                        chunk_id=f"{parent_id}_c{cid}",
                        parent_id=parent_id,
                        doc_id=doc_id,
                        url=url,
                        title=title,
                        effective_date=effective_date,
                        text=child_txt,
                        status=status,
                    )
                )
        else:
            # Chunk narrative lines in readable ~150-word blocks while preserving bullet boundaries
            buf: List[str] = []
            buf_words = 0
            w_idx = 0
            for ln in body_lines:
                clean_ln = re.sub(r"\s+", " ", ln).strip()
                if not clean_ln:
                    continue
                buf.append(clean_ln)
                buf_words += len(clean_ln.split())
                if buf_words >= 140:
                    snippet = "\n".join(buf)
                    child_txt = f"Document: {title} | Section: {heading} | Effective: {effective_date or 'Current'}\n{snippet}"
                    cid = hashlib.md5(f"{parent_id}_w_{w_idx}".encode()).hexdigest()[:12]
                    children.append(
                        ChildChunk(
                            chunk_id=f"{parent_id}_c{cid}",
                            parent_id=parent_id,
                            doc_id=doc_id,
                            url=url,
                            title=title,
                            effective_date=effective_date,
                            text=child_txt,
                            status=status,
                        )
                    )
                    w_idx += 1
                    buf = []
                    buf_words = 0
            if buf:
                snippet = "\n".join(buf)
                child_txt = f"Document: {title} | Section: {heading} | Effective: {effective_date or 'Current'}\n{snippet}"
                cid = hashlib.md5(f"{parent_id}_w_{w_idx}".encode()).hexdigest()[:12]
                children.append(
                    ChildChunk(
                        chunk_id=f"{parent_id}_c{cid}",
                        parent_id=parent_id,
                        doc_id=doc_id,
                        url=url,
                        title=title,
                        effective_date=effective_date,
                        text=child_txt,
                        status=status,
                    )
                )

    return parents, children


def html_to_structured_markdown(html: str) -> str:
    """Convert HTML <main> headings, lists, and <table> blocks into structured Markdown without nav noise."""
    soup = BeautifulSoup(html, "lxml" if _has_lxml() else "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "header", "noscript", "svg"]):
        tag.decompose()
    for role_el in soup.find_all(attrs={"role": lambda v: v and str(v).lower() in ("navigation", "banner", "contentinfo", "dialog")}):
        role_el.decompose()
    for noisy in soup.find_all(class_=lambda c: c and any(k in str(c).lower() for k in ("header", "footer", "navbar", "breadcrumb", "mega-menu", "cookie", "popup", "drawer"))):
        noisy.decompose()

    root = soup.find("main") or soup.find("article") or soup.body or soup
    out: List[str] = []
    seen_lines = set()
    ui_noise = {
        "apply now", "learn more", "open account", "know more", "click here",
        "benefits that match your lifestyle", "more product(s) like this",
        "quick links", "read more", "view all", "download", "get started",
        "we help you fulfill all your dreams", "invest in sips", "get video assistance",
        "apply for car loan", "apply for home loan", "apply for personal loan",
        "calculate emi", "check eligibility", "compare cards", "explore more",
        "enter a valid mobile number", "couldn’t find what you’re looking for?",
        "couldn't find what you're looking for?", "was this helpful?",
        "please do not include any personal details in your comment.",
        "ask auro", "call us", "email us", "all requests",
    }
    noise_prefixes = ("wait time:", "response time:", "loading...")
    for el in root.find_all(["h1", "h2", "h3", "h4", "p", "li", "table"]):
        if el.find_parent("table") is not None and el.name != "table":
            continue
        if el.name in ("h1", "h2", "h3", "h4"):
            lvl = "#" * min(3, int(el.name[1]))
            txt = re.sub(r"\s+", " ", el.get_text(" ", strip=True)).strip()
            low_t = txt.lower()
            if txt and low_t not in ui_noise and not low_t.startswith(noise_prefixes) and txt not in seen_lines:
                seen_lines.add(txt)
                out.append(f"\n{lvl} {txt}")
        elif el.name == "table":
            rows = []
            for tr in el.find_all("tr"):
                cells = [re.sub(r"\s+", " ", c.get_text(" ", strip=True)).strip() for c in tr.find_all(["th", "td"])]
                if any(cells):
                    rows.append("| " + " | ".join(cells) + " |")
            if len(rows) >= 2:
                cols = rows[0].count("|") - 1
                sep = "| " + " | ".join(["---"] * max(1, cols)) + " |"
                out.append("\n".join([rows[0], sep] + rows[1:]))
        elif el.name == "li":
            txt = re.sub(r"\s+", " ", el.get_text(" ", strip=True)).strip()
            low_t = txt.lower()
            if txt and len(txt) > 3 and low_t not in ui_noise and not low_t.startswith(noise_prefixes) and txt not in seen_lines:
                seen_lines.add(txt)
                out.append(f"- {txt}")
        else:
            txt = re.sub(r"\s+", " ", el.get_text(" ", strip=True)).strip()
            low_t = txt.lower()
            if txt and len(txt) > 3 and low_t not in ui_noise and not low_t.startswith(noise_prefixes) and txt not in seen_lines:
                seen_lines.add(txt)
                out.append(txt)
    return "\n".join(out)


def _has_lxml() -> bool:
    try:
        import lxml  # noqa: F401
        return True
    except Exception:
        return False
