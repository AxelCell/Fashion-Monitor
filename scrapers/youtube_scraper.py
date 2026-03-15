"""
YouTube Data API v3 scraper for fashion trend signals.
Uses requests directly (googleapiclient has IPv6/timeout issues on some networks).

Searches for fashion haul, style guide, and trend videos.
Captures: title, description, view_count, like_count, comment_count.
Engagement value = views + (likes × 10) + (comments × 5)
"""
from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Any

import requests

from config.settings import config, features
from scrapers.base_scraper import BaseScraper, make_item

logger = logging.getLogger(__name__)

_API_BASE = "https://www.googleapis.com/youtube/v3"

# Search queries — each returns up to 25 results
_SEARCH_QUERIES = [
    "fashion haul 2026",
    "outfit ideas spring 2026",
    "style guide women 2026",
    "style guide men 2026",
    "fashion trend 2026",
    "what to wear 2026",
    "fashion week 2026",
    "aesthetic outfits 2026",
    "streetwear 2026",
    "get ready with me fashion",
    "old money fashion",
    "quiet luxury outfit",
    "minimalist fashion",
    "fashion tips",
    "capsule wardrobe 2026",
]

_MAX_RESULTS_PER_QUERY = 25
_PUBLISHED_AFTER_DAYS = 90


class YouTubeScraper(BaseScraper):
    source_name = "youtube"

    def scrape(self) -> list[dict]:
        if not features.youtube_enabled:
            logger.warning("[youtube] YOUTUBE_API_KEY not set — returning empty results")
            return []

        results: list[dict] = []
        published_after = (
            datetime.now(timezone.utc) - timedelta(days=_PUBLISHED_AFTER_DAYS)
        ).strftime("%Y-%m-%dT%H:%M:%SZ")

        for query in _SEARCH_QUERIES:
            try:
                items = self._search_videos(query, published_after)
                results.extend(items)
                self.delay(1.0, 2.0)
            except requests.HTTPError as exc:
                logger.warning("[youtube] API error for query '%s': %s", query, exc)
                if exc.response is not None and exc.response.status_code == 403:
                    logger.error("[youtube] Quota likely exhausted — stopping")
                    break
            except Exception as exc:
                logger.warning("[youtube] Unexpected error for query '%s': %s", query, exc)

        logger.info("[youtube] Total items: %d", len(results))
        return results

    def _get(self, endpoint: str, params: dict) -> dict:
        """REST call to YouTube Data API v3 with retry logic."""
        params["key"] = config.YOUTUBE_API_KEY
        url = f"{_API_BASE}/{endpoint}"
        resp = self.get(url, params=params, timeout=45)
        if resp is None:
            raise requests.ConnectionError(f"Failed to reach {endpoint} after retries")
        resp.raise_for_status()
        return resp.json()

    def _search_videos(self, query: str, published_after: str) -> list[dict]:
        """Search YouTube and enrich results with video statistics."""
        search_data = self._get("search", {
            "q": query,
            "part": "snippet",
            "type": "video",
            "maxResults": _MAX_RESULTS_PER_QUERY,
            "publishedAfter": published_after,
            "relevanceLanguage": "en",
            "safeSearch": "moderate",
        })

        video_ids = [item["id"]["videoId"] for item in search_data.get("items", [])]
        if not video_ids:
            return []

        stats_data = self._get("videos", {
            "id": ",".join(video_ids),
            "part": "statistics,snippet",
        })

        items: list[dict] = []
        for video in stats_data.get("items", []):
            snippet = video.get("snippet", {})
            stats = video.get("statistics", {})
            video_id = video["id"]

            views    = int(stats.get("viewCount", 0))
            likes    = int(stats.get("likeCount", 0))
            comments = int(stats.get("commentCount", 0))
            engagement = views + (likes * 10) + (comments * 5)

            title = snippet.get("title", "")
            description = snippet.get("description", "")[:500]

            keywords = self._extract_keywords_from_text(title + " " + description)

            for kw in keywords:
                thumbnail_url = (
                    snippet.get("thumbnails", {}).get("high", {}).get("url")
                    or snippet.get("thumbnails", {}).get("default", {}).get("url", "")
                )
                items.append(make_item(
                    keyword=kw,
                    context_text=f"{title} — {description[:200]}",
                    source_url=f"https://www.youtube.com/watch?v={video_id}",
                    source_name=self.source_name,
                    engagement_value=engagement,
                    image_urls=[thumbnail_url] if thumbnail_url else [],
                ))

        return items

    _FASHION_PATTERN = re.compile(
        r"\b("
        r"denim|jeans|jacket|blazer|trench|coat|cardigan|hoodie|sweater|"
        r"dress|skirt|trousers|pants|shorts|leggings|"
        r"sneakers|loafers|boots|heels|sandals|mules|"
        r"bag|tote|clutch|handbag|crossbody|"
        r"old money|quiet luxury|coquette|y2k|coastal grandmother|"
        r"gorpcore|dark academia|cottagecore|streetwear|hypebeast|"
        r"minimalist|maximalist|aesthetic|capsule wardrobe|"
        r"linen|silk|velvet|leather|mesh|satin|cotton|"
        r"oversized|fitted|cropped|midi|maxi|mini|"
        r"monochrome|colour block|print|pattern|floral|plaid|stripes"
        r")\b",
        re.IGNORECASE,
    )

    def _extract_keywords_from_text(self, text: str) -> list[str]:
        matches = list(set(m.lower() for m in self._FASHION_PATTERN.findall(text)))
        if not matches:
            words = re.findall(r"[a-z]{4,}", text.lower())
            matches = list(set(words[:5]))
        return matches[:8]
