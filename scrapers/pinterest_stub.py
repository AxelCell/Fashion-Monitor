"""
Pinterest scraper — STUB.
Returns empty list and logs a message until Pinterest API approval.
When API is approved:
1. Set PINTEREST_API_KEY in .env
2. Flip features.pinterest_enabled = True in config/settings.py
3. Replace this file with a real implementation
"""
import logging
from scrapers.base_scraper import BaseScraper

logger = logging.getLogger(__name__)


class PinterestScraper(BaseScraper):
    source_name = "pinterest"

    def scrape(self) -> list[dict]:
        logger.info("[pinterest] Stub active — Pinterest API approval pending. Returning empty results.")
        return []
