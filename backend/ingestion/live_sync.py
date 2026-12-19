"""Real-time live sitemap crawler & incremental indexer for https://www.au.bank.in."""

import argparse
import json

from backend.config import settings
from backend.ingestion.crawler import CompliantSitemapCrawler
from backend.retrieval.hybrid_store import HybridKnowledgeStore

PRIORITY_AU_BANK_URLS = [
    "https://www.au.bank.in/about-us",
    "https://www.au.bank.in/interest-rates/fixed-deposit-interest-rates",
    "https://www.au.bank.in/interest-rates/savings-account-interest-rates",
    "https://www.au.bank.in/interest-rates/recurring-deposits-interest-rates",
    "https://www.au.bank.in/personal-banking/savings-account",
    "https://www.au.bank.in/personal-banking/savings-account/digital-savings-account",
    "https://www.au.bank.in/personal-banking/savings-account/bsbda-savings-account",
    "https://www.au.bank.in/personal-banking/current-account/regular-current-account",
    "https://www.au.bank.in/personal-banking/home-loan",
    "https://www.au.bank.in/personal-banking/personal-loan",
    "https://www.au.bank.in/personal-banking/gold-loan",
    "https://www.au.bank.in/business-banking/vehicle-loan/car-loan",
    "https://www.au.bank.in/nri-banking/savings-account",
    "https://www.au.bank.in/interest-rates/au-fcnr",
    "https://www.au.bank.in/personal-banking/bank-locker",
    "https://www.au.bank.in/schedule-of-charges-for-fastag",
    "https://www.au.bank.in/personal-banking/digital-banking/video-banking",
    "https://www.au.bank.in/personal-banking/digital-banking/au-0101-mobile-banking-app",
    "https://www.au.bank.in/personal-banking/digital-banking/au-0101/au-0101-netbanking",
    "https://www.au.bank.in/support/contact-us",
    "https://www.au.bank.in/support/contact-us/retail/payments/fund-transfers/what-is-the-difference-between-upi-imps-neft-and-rtgs",
    "https://www.au.bank.in/support/contact-us/retail/payments/fund-transfers/how-can-i-transfer-money-make-payment-with-upi-on-au-0101-app",
    "https://www.au.bank.in/support/contact-us/retail/payments/fund-transfers/how-can-i-transfer-money-using-imps-neft-rtgs-on-au-0101-app",
    "https://www.au.bank.in/personal-banking/credit-cards/altura-credit-card",
]


def sync_live_au_bank(max_urls: int = 35, base_url: str = "https://www.au.bank.in") -> dict:
    store = HybridKnowledgeStore(settings.db_path)
    crawler = CompliantSitemapCrawler()
    disc = crawler.discover_sitemap_urls(base_url=base_url, max_urls=max_urls)
    seen = {u["url"] if isinstance(u, dict) else u for u in []}
    target_urls = []
    # Always guarantee core multi-category URLs lead first, followed by live sitemap URLs
    for u in PRIORITY_AU_BANK_URLS + [x["url"] if isinstance(x, dict) else x for x in disc["urls"]]:
        if u not in seen:
            seen.add(u)
            target_urls.append(u)
    target_urls = target_urls[:max_urls]
    used_fallback = len(disc["urls"]) == 0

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
