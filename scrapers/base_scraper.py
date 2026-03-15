"""
Abstract base scraper — all scrapers inherit from this.
Provides: retry logic, rate limiting, user-agent rotation, standard output schema.

Standard output dict per scraped item:
{
    "keyword":          str,   # the trend keyword / topic
    "context_text":     str,   # surrounding sentence or paragraph
    "source_url":       str,   # page URL where this was found
    "source_name":      str,   # scraper identifier (e.g. "vogue")
    "engagement_value": int,   # views/likes/saves, 0 if unavailable
    "image_urls":       list[str],  # images found on the same page/item
    "scraped_at":       str,   # ISO timestamp
}
"""
from __future__ import annotations

import logging
import random
import time
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import Any

import requests

logger = logging.getLogger(__name__)

# ── User agent pool ───────────────────────────────────────────────────────────

_USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36 Edg/123.0.0.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_4_1) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4.1 Safari/605.1.15",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:125.0) Gecko/20100101 Firefox/125.0",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_4_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4.1 Mobile/15E148 Safari/604.1",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36 OPR/107.0.0.0",
]


def _random_ua() -> str:
    return random.choice(_USER_AGENTS)


# ── Standard item builder ─────────────────────────────────────────────────────

def make_item(
    keyword: str,
    context_text: str = "",
    source_url: str = "",
    source_name: str = "unknown",
    engagement_value: int = 0,
    image_urls: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "keyword": keyword.strip().lower(),
        "context_text": context_text.strip(),
        "source_url": source_url,
        "source_name": source_name,
        "engagement_value": max(0, engagement_value),
        "image_urls": image_urls or [],
        "scraped_at": datetime.now(timezone.utc).isoformat(),
    }


# ── Base class ────────────────────────────────────────────────────────────────

class BaseScraper(ABC):
    """
    Abstract base for all scrapers.

    Subclasses must implement:
        source_name (str class attribute)
        scrape() -> list[dict]

    Subclasses can use:
        self.get(url)       — HTTP GET with retry + UA rotation
        self.delay(lo, hi)  — polite random sleep
    """

    source_name: str = "unknown"

    # Retry settings
    _MAX_RETRIES = 3
    _RETRY_DELAYS = (2, 4, 8)  # seconds between retries (exponential)

    # Polite delay range between requests (seconds)
    _DELAY_LO = 2.0
    _DELAY_HI = 5.0

    def __init__(self) -> None:
        self._session = requests.Session()
        self._ua = _random_ua()  # consistent UA per session (like a real browser)
        self._session.headers.update({
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
            "Accept-Encoding": "gzip, deflate, br",
            "DNT": "1",
            "Connection": "keep-alive",
            "Upgrade-Insecure-Requests": "1",
        })

    @abstractmethod
    def scrape(self) -> list[dict]:
        """
        Perform scraping and return a list of standard item dicts.
        Must handle its own exceptions internally and return partial results
        rather than raising — the pipeline must keep running if one scraper fails.
        """
        ...

    def get(
        self,
        url: str,
        referer: str | None = None,
        timeout: int = 15,
        extra_headers: dict | None = None,
        params: dict | None = None,
    ) -> requests.Response | None:
        """
        HTTP GET with user-agent rotation and exponential-backoff retry.
        Returns None on persistent failure (never raises).
        """
        headers = {"User-Agent": self._ua}
        if referer:
            headers["Referer"] = referer
        if extra_headers:
            headers.update(extra_headers)

        for attempt, delay in enumerate(self._RETRY_DELAYS, start=1):
            try:
                resp = self._session.get(url, headers=headers, timeout=timeout, params=params)
                if resp.status_code == 200:
                    if attempt > 1:
                        logger.info("[%s] Succeeded on attempt %d for %s", self.source_name, attempt, url[:80])
                    return resp
                if resp.status_code in (429, 503):
                    logger.warning(
                        "[%s] Rate limited (%d) on attempt %d/%d — waiting %ds",
                        self.source_name, resp.status_code, attempt, self._MAX_RETRIES, delay * 2,
                    )
                    time.sleep(delay * 2)
                    continue
                logger.warning(
                    "[%s] HTTP %d for %s (attempt %d/%d)",
                    self.source_name, resp.status_code, url, attempt, self._MAX_RETRIES,
                )
            except requests.RequestException as exc:
                logger.warning(
                    "[%s] Request error on attempt %d/%d: %s",
                    self.source_name, attempt, self._MAX_RETRIES, exc,
                )
            if attempt < self._MAX_RETRIES:
                time.sleep(delay)

        logger.error("[%s] Failed to fetch %s after %d attempts", self.source_name, url, self._MAX_RETRIES)
        return None

    def delay(self, lo: float | None = None, hi: float | None = None) -> None:
        """Polite random sleep between requests."""
        time.sleep(random.uniform(lo or self._DELAY_LO, hi or self._DELAY_HI))

    def make_item(
        self,
        keyword: str,
        context_text: str = "",
        source_url: str = "",
        engagement_value: int = 0,
        image_url: str = "",
        image_urls: list[str] | None = None,
    ) -> dict:
        """
        Convenience wrapper around the module-level make_item that injects
        self.source_name and normalises image_url / image_urls.
        """
        urls = image_urls or ([image_url] if image_url else [])
        return make_item(
            keyword=keyword,
            context_text=context_text,
            source_url=source_url,
            source_name=self.source_name,
            engagement_value=engagement_value,
            image_urls=urls,
        )

    def run(self) -> list[dict]:
        """
        Public entry point. Wraps scrape() with top-level exception guard.
        Returns [] on total failure so the pipeline always continues.
        """
        logger.info("[%s] Starting scrape...", self.source_name)
        try:
            results = self.scrape()
            logger.info("[%s] Collected %d items", self.source_name, len(results))
            return results
        except Exception as exc:
            logger.error("[%s] Scraper crashed: %s", self.source_name, exc, exc_info=True)
            return []
