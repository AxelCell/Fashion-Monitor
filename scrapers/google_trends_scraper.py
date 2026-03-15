"""
Google Trends scraper using pytrends (free, no API key required).

Queries fashion/style keywords and captures:
- Top related queries (frequency-based)
- Rising queries (high velocity — these get boosted velocity_score weight)
"""
from __future__ import annotations

import logging
import time
from datetime import datetime, timezone

# urllib3 2.0+ renamed method_whitelist → allowed_methods; pytrends calls Retry(method_whitelist=...)
# Patch __init__ to silently remap the old kwarg before pytrends is imported.
try:
    import urllib3.util.retry as _retry_mod
    _orig_retry_init = _retry_mod.Retry.__init__
    def _patched_retry_init(self, *args, **kwargs):
        if "method_whitelist" in kwargs:
            kwargs.setdefault("allowed_methods", kwargs.pop("method_whitelist"))
        _orig_retry_init(self, *args, **kwargs)
    _retry_mod.Retry.__init__ = _patched_retry_init
except Exception:
    pass

from pytrends.request import TrendReq

from scrapers.base_scraper import BaseScraper, make_item

logger = logging.getLogger(__name__)

# Fashion keyword seeds — pytrends finds related queries for each
_SEED_KEYWORDS = [
    "fashion trends",
    "outfit ideas",
    "street style",
    "what to wear",
    "fashion aesthetic",
    "spring fashion 2026",
    "summer fashion 2026",
    "fall fashion 2026",
    "winter fashion 2026",
    "fashion haul",
    "style guide",
    "wardrobe essentials",
    "trending clothes",
]

# pytrends category for fashion (categoryId=185 in Google Trends)
_FASHION_CATEGORY = 185


class GoogleTrendsScraper(BaseScraper):
    source_name = "google_trends"

    # Rising queries get a velocity multiplier when scored
    _RISING_VELOCITY_MULTIPLIER = 2.5

    def __init__(self) -> None:
        super().__init__()
        self._pt = TrendReq(hl="en-US", tz=0, timeout=(10, 25), retries=3, backoff_factor=1.5)

    def scrape(self) -> list[dict]:
        results: list[dict] = []

        # Process seed keywords in batches of 5 (pytrends limit)
        batches = [_SEED_KEYWORDS[i:i+5] for i in range(0, len(_SEED_KEYWORDS), 5)]

        for batch in batches:
            try:
                self._pt.build_payload(
                    batch,
                    cat=_FASHION_CATEGORY,
                    timeframe="now 7-d",
                    geo="",
                )
                related = self._pt.related_queries()

                for seed in batch:
                    seed_data = related.get(seed, {})

                    # Top queries (frequency-based)
                    top_df = seed_data.get("top")
                    if top_df is not None and not top_df.empty:
                        for _, row in top_df.iterrows():
                            results.append(make_item(
                                keyword=str(row.get("query", "")),
                                context_text=f"Google Trends top query related to '{seed}'",
                                source_url="https://trends.google.com",
                                source_name=self.source_name,
                                engagement_value=int(row.get("value", 0)),
                            ))

                    # Rising queries — tag with high engagement signal
                    rising_df = seed_data.get("rising")
                    if rising_df is not None and not rising_df.empty:
                        for _, row in rising_df.iterrows():
                            raw_value = str(row.get("value", "0")).replace("+", "").replace("%", "").replace(",", "")
                            try:
                                value = int(float(raw_value))
                            except ValueError:
                                value = 500  # "Breakout" terms show text, assign high value

                            results.append(make_item(
                                keyword=str(row.get("query", "")),
                                context_text=f"Google Trends RISING query related to '{seed}' — velocity signal",
                                source_url="https://trends.google.com",
                                source_name=f"{self.source_name}_rising",
                                engagement_value=int(value * self._RISING_VELOCITY_MULTIPLIER),
                            ))

                # Polite delay between pytrends requests
                time.sleep(3)

            except Exception as exc:
                logger.warning("[google_trends] Failed batch %s: %s", batch, exc)
                time.sleep(10)  # back off longer after error
                continue

        # Also pull interest over time for top trends (gives us momentum data)
        results.extend(self._scrape_trending_searches())

        logger.info("[google_trends] Total items collected: %d", len(results))
        return results

    def _scrape_trending_searches(self) -> list[dict]:
        """Pull daily trending searches for fashion category."""
        items: list[dict] = []
        try:
            trending = self._pt.trending_searches(pn="united_states")
            for query in trending[0].tolist()[:30]:  # top 30
                query_str = str(query).lower()
                # Simple fashion relevance filter
                fashion_words = {
                    "fashion", "style", "outfit", "clothes", "wear", "dress",
                    "trend", "aesthetic", "look", "wardrobe", "clothing",
                }
                if any(fw in query_str for fw in fashion_words):
                    items.append(make_item(
                        keyword=query_str,
                        context_text="Google Trends daily trending search",
                        source_url="https://trends.google.com/trends/trendingsearches/daily",
                        source_name=self.source_name,
                        engagement_value=200,
                    ))
        except Exception as exc:
            logger.warning("[google_trends] Trending searches failed: %s", exc)
        return items
