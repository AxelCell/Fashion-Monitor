"""
Image Fetcher
=============
Downloads images from URLs with proper headers (Referer, User-Agent)
so fashion sites don't block the requests. Saves raw files to
.tmp/images/<trend_slug>/ and returns local paths.

Features:
- Rotating user agents
- Referer header set to the source domain
- Timeout + retry (3 attempts)
- Skips already-cached files (SHA256 check via image_cache)
- Returns None on failure — never raises
"""
from __future__ import annotations

import hashlib
import logging
import random
import time
from pathlib import Path
from urllib.parse import urlparse

import requests

from config.settings import config

logger = logging.getLogger(__name__)

_USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:125.0) Gecko/20100101 Firefox/125.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_4_1) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4.1 Safari/605.1.15",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
]

_MAX_RETRIES = 3
_TIMEOUT = 15  # seconds
_MIN_SIZE_BYTES = 5_000   # ignore tiny files (icons, 1px spacers)
_MAX_SIZE_BYTES = 20_000_000  # 20 MB cap


def _random_ua() -> str:
    return random.choice(_USER_AGENTS)


def _referer_for(url: str) -> str:
    """Extract scheme+host to use as Referer."""
    parsed = urlparse(url)
    return f"{parsed.scheme}://{parsed.netloc}/"


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _ext_from_url(url: str) -> str:
    """Guess file extension from URL, default to .jpg."""
    path = urlparse(url).path.lower()
    for ext in (".jpg", ".jpeg", ".png", ".webp", ".gif"):
        if path.endswith(ext):
            return ext.replace(".jpeg", ".jpg")
    return ".jpg"


def fetch_image(
    url: str,
    trend_slug: str,
    session: requests.Session | None = None,
) -> Path | None:
    """
    Download a single image URL and save it under .tmp/images/<trend_slug>/.

    Returns the local Path on success, None on failure.
    Does NOT process or validate — call image_validator after.
    """
    if not url or not url.startswith("http"):
        return None

    save_dir = config.IMAGE_CACHE_DIR / trend_slug
    save_dir.mkdir(parents=True, exist_ok=True)

    own_session = session is None
    sess = session or requests.Session()

    for attempt in range(1, _MAX_RETRIES + 1):
        try:
            headers = {
                "User-Agent": _random_ua(),
                "Referer": _referer_for(url),
                "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.9",
            }
            resp = sess.get(url, headers=headers, timeout=_TIMEOUT, stream=True)

            if resp.status_code == 429:
                wait = 5 * attempt
                logger.warning("[fetcher] Rate limited on %s — waiting %ds", url, wait)
                time.sleep(wait)
                continue

            if resp.status_code != 200:
                logger.debug("[fetcher] HTTP %d for %s", resp.status_code, url)
                break

            content_type = resp.headers.get("Content-Type", "")
            if "image" not in content_type and "octet-stream" not in content_type:
                logger.debug("[fetcher] Not an image content-type: %s for %s", content_type, url)
                return None

            data = resp.content
            if len(data) < _MIN_SIZE_BYTES:
                logger.debug("[fetcher] Too small (%d bytes): %s", len(data), url)
                return None
            if len(data) > _MAX_SIZE_BYTES:
                logger.debug("[fetcher] Too large (%d bytes): %s", len(data), url)
                return None

            file_hash = _sha256(data)
            ext = _ext_from_url(url)
            filename = f"{file_hash[:16]}{ext}"
            local_path = save_dir / filename

            if local_path.exists():
                logger.debug("[fetcher] Already cached: %s", local_path.name)
                return local_path

            local_path.write_bytes(data)
            logger.debug("[fetcher] Saved %s (%d KB)", local_path.name, len(data) // 1024)
            return local_path

        except requests.RequestException as exc:
            logger.warning("[fetcher] Attempt %d/%d failed for %s: %s",
                           attempt, _MAX_RETRIES, url, exc)
            if attempt < _MAX_RETRIES:
                time.sleep(attempt * 2)

    if own_session:
        sess.close()

    logger.warning("[fetcher] Failed to fetch: %s", url)
    return None


def fetch_images_for_trend(
    urls: list[str],
    trend_slug: str,
    max_images: int = 20,
) -> list[Path]:
    """
    Fetch up to `max_images` images for a trend.
    Returns list of successfully downloaded local paths.
    """
    sess = requests.Session()
    results: list[Path] = []

    for url in urls[:max_images]:
        path = fetch_image(url, trend_slug, session=sess)
        if path:
            results.append(path)
        time.sleep(random.uniform(0.5, 1.5))  # polite delay

    sess.close()
    logger.info("[fetcher] %s: %d/%d images fetched", trend_slug, len(results), len(urls[:max_images]))
    return results
