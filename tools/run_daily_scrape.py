#!/usr/bin/env python3
"""
WAT Tool: Daily Fashion Trend Scrape
=====================================
Runs all available scrapers, stores results in raw_data_points table,
and writes JSON dumps to .tmp/raw_scrapes/YYYY-MM-DD/.

Exit codes:
  0 — success (≥3 sources returned data)
  1 — partial failure (<3 sources returned data)
  2 — critical error (database write failed)

Usage:
  python tools/run_daily_scrape.py
  python tools/run_daily_scrape.py --dry-run    (print counts, don't write to DB)
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import date, datetime, timezone
from pathlib import Path

# Make project root importable
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config.settings import config, features, print_status
from database.db import init_db, get_session
from database.models import RawDataPoint
from config.source_weights import get_trend_weight

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("run_daily_scrape")


def load_scrapers():
    """Dynamically load all available scrapers."""
    from scrapers.google_trends_scraper import GoogleTrendsScraper
    from scrapers.youtube_scraper import YouTubeScraper
    from scrapers.vogue_scraper import VogueScraper
    from scrapers.elle_scraper import ElleScraper
    from scrapers.gq_scraper import GQScraper
    from scrapers.hypebeast_scraper import HypebeastScraper
    from scrapers.highsnobiety_scraper import HighsnobietyScraper
    from scrapers.wwd_scraper import WWDScraper
    from scrapers.zara_scraper import ZaraScraper
    from scrapers.hm_scraper import HMScraper
    from scrapers.asos_scraper import ASOSScraper
    from scrapers.netaporter_scraper import NetAPorterScraper
    from scrapers.shein_scraper import SheinScraper
    from scrapers.pinterest_stub import PinterestScraper
    from scrapers.reddit_stub import RedditScraper

    scrapers = [
        GoogleTrendsScraper(),
        VogueScraper(),
        ElleScraper(),
        GQScraper(),
        HypebeastScraper(),
        HighsnobietyScraper(),
        WWDScraper(),
        ZaraScraper(),
        HMScraper(),
        ASOSScraper(),
        NetAPorterScraper(),
        SheinScraper(),
    ]

    if features.youtube_enabled:
        scrapers.append(YouTubeScraper())
    else:
        logger.info("YouTube scraper disabled — set YOUTUBE_API_KEY to enable")

    if features.pinterest_enabled:
        scrapers.append(PinterestScraper())

    if features.reddit_enabled:
        scrapers.append(RedditScraper())

    return scrapers


def run_scrape(dry_run: bool = False) -> int:
    """Run all scrapers. Returns exit code."""
    print_status()
    logger.info("=" * 55)
    logger.info("  Fashion Report — Daily Scrape")
    logger.info("  Date: %s", date.today().isoformat())
    logger.info("=" * 55)

    if not dry_run:
        init_db()

    scrapers = load_scrapers()
    today_str = date.today().isoformat()
    dump_dir = config.RAW_SCRAPE_DIR / today_str
    dump_dir.mkdir(parents=True, exist_ok=True)

    all_results: list[dict] = []
    successful_sources: list[str] = []
    failed_sources: list[str] = []

    for scraper in scrapers:
        logger.info("Running: %s", scraper.source_name)
        try:
            items = scraper.run()
            all_results.extend(items)

            # Save raw JSON dump
            dump_path = dump_dir / f"{scraper.source_name}.json"
            with open(dump_path, "w", encoding="utf-8") as f:
                json.dump(items, f, indent=2, ensure_ascii=False)

            if items:
                successful_sources.append(scraper.source_name)
                logger.info("  ✓ %s: %d items → %s", scraper.source_name, len(items), dump_path.name)
            else:
                logger.warning("  ⚠ %s: 0 items (stub or no data)", scraper.source_name)

        except Exception as exc:
            failed_sources.append(scraper.source_name)
            logger.error("  ✗ %s crashed: %s", scraper.source_name, exc, exc_info=True)

            # Log error to file
            error_log = config.BASE_DIR / "scrape_errors.log"
            with open(error_log, "a") as ef:
                ef.write(f"{datetime.now(timezone.utc).isoformat()} | {scraper.source_name} | {exc}\n")

    logger.info("-" * 45)
    logger.info("Total items collected: %d", len(all_results))
    logger.info("Successful sources:    %s", successful_sources or ["none"])
    logger.info("Failed sources:        %s", failed_sources or ["none"])

    if dry_run:
        logger.info("DRY RUN — skipping database write")
        return 0 if len(successful_sources) >= 3 else 1

    # Write to database
    if all_results:
        try:
            _write_to_db(all_results)
        except Exception as exc:
            logger.error("Database write failed: %s", exc, exc_info=True)
            return 2

    # Exit code logic: 0 if ≥3 sources succeeded, 1 if <3
    exit_code = 0 if len(successful_sources) >= 3 else 1
    if exit_code == 1:
        logger.warning("Fewer than 3 sources returned data — check scrape_errors.log")

    logger.info("Daily scrape complete. Exit code: %d", exit_code)
    return exit_code


def _write_to_db(items: list[dict]) -> None:
    """Batch-insert all scraped items into raw_data_points."""
    records_added = 0
    skipped = 0

    with get_session() as session:
        for item in items:
            keyword = item.get("keyword", "").strip()
            if not keyword or len(keyword) < 2:
                skipped += 1
                continue

            record = RawDataPoint(
                trend_id=None,  # will be linked during analysis phase
                source_name=item.get("source_name", "unknown"),
                source_url=item.get("source_url", ""),
                scraped_at=datetime.now(timezone.utc),
                raw_keyword=keyword[:200],
                context_text=(item.get("context_text") or "")[:1000],
                engagement_value=int(item.get("engagement_value", 0)),
                source_authority=get_trend_weight(item.get("source_name", "unknown")),
            )
            session.add(record)
            records_added += 1

    logger.info("DB write complete: %d records added, %d skipped", records_added, skipped)


def main() -> None:
    parser = argparse.ArgumentParser(description="Fashion Report — Daily Scraper")
    parser.add_argument("--dry-run", action="store_true", help="Collect data but don't write to DB")
    args = parser.parse_args()

    exit_code = run_scrape(dry_run=args.dry_run)
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
