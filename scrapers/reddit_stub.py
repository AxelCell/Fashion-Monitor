"""
Reddit scraper — STUB.
Returns empty list and logs a message until Reddit API registration is complete.
When Reddit API is ready:
1. Set REDDIT_CLIENT_ID and REDDIT_CLIENT_SECRET in .env
2. Flip features.reddit_enabled = True in config/settings.py
3. Replace this file with a real PRAW implementation
Target subreddits: r/fashion, r/streetwear, r/femalefashionadvice, r/malefashionadvice
"""
import logging
from scrapers.base_scraper import BaseScraper

logger = logging.getLogger(__name__)


class RedditScraper(BaseScraper):
    source_name = "reddit"

    def scrape(self) -> list[dict]:
        logger.info("[reddit] Stub active — Reddit API registration pending. Returning empty results.")
        return []
