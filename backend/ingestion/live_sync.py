"""Real-time live sitemap crawler & incremental indexer for https://www.au.bank.in."""

import argparse
import json

from backend.config import settings
from backend.ingestion.crawler import CompliantSitemapCrawler
from backend.retrieval.hybrid_store import HybridKnowledgeStore

PRIORITY_AU_BANK_URLS = [
    "https://www.au.bank.in/interest-rates/fixed-deposit-interest-rates",
    "https://www.au.bank.in/interest-rates/savings-account-interest-rates",
    "https://www.au.bank.in/interest-rates/recurring-deposits-interest-rates",
    "https://www.au.bank.in/personal-banking/savings-account",
    "https://www.au.bank.in/personal-banking/savings-account/digital-savings-account",
    "https://www.au.bank.in/personal-banking/savings-account/bsbda-savings-account",
    "https://www.au.bank.in/premium-banking/credit-cards/zenith-plus-credit-card",
    "https://www.au.bank.in/premium-banking/cards/credit-cards",
    "https://www.au.bank.in/personal-banking/term-deposits/fixed-deposits/regular-fixed-deposits",
    "https://www.au.bank.in/personal-banking/home-loan",
    "https://www.au.bank.in/personal-banking/digital-banking/video-banking",
    "https://www.au.bank.in/personal-banking/digital-banking/au-0101-mobile-banking-app",
    "https://www.au.bank.in/personal-banking/current-account",
    "https://www.au.bank.in/support/contact-us",
]


def sync_live_au_bank(max_urls: int = 25, base_url: str = "https://www.au.bank.in") -> dict:
    store = HybridKnowledgeStore(settings.db_path)
    crawler = CompliantSitemapCrawler()
    disc = crawler.discover_sitemap_urls(base_url=base_url, max_urls=max_urls)
    target_urls = disc["urls"]
    used_fallback = False
    if not target_urls:
        used_fallback = True
        target_urls = PRIORITY_AU_BANK_URLS[:max_urls]

    fetched = crawler.fetch_and_parse_urls(
        target_urls,
        known_metadata=store.get_known_crawl_metadata(),
        max_fetch=max_urls,
    )
    upsert = store.upsert_crawled_documents(
        fetched["documents"],
        errors=disc["errors"] + fetched["errors"],
    )
    summary = {
        "discovered": len(target_urls),
        "used_priority_fallback": used_fallback,
        "fetched": fetched["fetched_count"],
        "skipped_unchanged": fetched["skipped_unchanged"],
        "upsert": upsert,
        "errors": (disc["errors"] + fetched["errors"])[:10],
    }
    store.conn.close()
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Live crawl & index AU Bank public website")
    parser.add_argument("--max-urls", type=int, default=25)
    args = parser.parse_args()
    print(json.dumps(sync_live_au_bank(max_urls=args.max_urls), indent=2))
