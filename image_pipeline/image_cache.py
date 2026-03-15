"""
Image Cache
===========
SQLite-backed registry for downloaded images.

Responsibilities:
  - Track every image by SHA256 hash (exact dedup)
  - Track every image by pHash (perceptual dedup — Hamming distance <= 10)
  - Store metadata: local path, source URL, trend slug, dominant colors, timestamps
  - Auto-evict entries older than 90 days (files deleted, DB rows removed)
  - Cross-report dedup: flag images already used in a report build session

pHash: uses imagehash library. Two images are near-identical if their
Hamming distance (out of 64 bits) is <= PHASH_THRESHOLD.
"""
from __future__ import annotations

import hashlib
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path

logger = logging.getLogger(__name__)

PHASH_THRESHOLD = 10          # Hamming distance <= 10 = near-duplicate
EVICTION_DAYS = 90            # Remove images not accessed in 90 days


# ---------------------------------------------------------------------------
# Hash utilities
# ---------------------------------------------------------------------------

def sha256_of_file(path: Path) -> str:
    """Compute SHA256 hash of a file's contents."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def phash_of_file(path: Path) -> str | None:
    """
    Compute perceptual hash string of an image.
    Returns None if imagehash is not installed or image is invalid.
    """
    try:
        import imagehash
        from PIL import Image as PILImage
        img = PILImage.open(path).convert("RGB")
        return str(imagehash.phash(img))
    except Exception as exc:
        logger.debug("[cache] pHash failed for %s: %s", path.name, exc)
        return None


def phash_distance(hash1: str, hash2: str) -> int:
    """
    Hamming distance between two pHash strings.
    Returns large number on error.
    """
    try:
        import imagehash
        h1 = imagehash.hex_to_hash(hash1)
        h2 = imagehash.hex_to_hash(hash2)
        return h1 - h2
    except Exception:
        return 999


def are_near_duplicates(hash1: str, hash2: str) -> bool:
    """Return True if two pHash strings are near-identical."""
    return phash_distance(hash1, hash2) <= PHASH_THRESHOLD


# ---------------------------------------------------------------------------
# DB-backed cache operations
# ---------------------------------------------------------------------------

def register_image(
    local_path: Path,
    source_url: str,
    trend_slug: str,
    session,
    dominant_colors: list[str] | None = None,
    is_real_photo: bool = True,
    trend_id: int | None = None,
) -> "Image | None":
    """
    Register a downloaded image in the DB.

    - Checks SHA256 — if already registered, updates last_accessed and returns existing row
    - Checks pHash — if near-duplicate found, logs warning and returns None (don't store)
    - On new image: inserts row and returns it

    Returns the Image ORM object or None if duplicate/error.
    """
    from database.models import Image as ImageModel

    if not local_path.exists():
        logger.warning("[cache] File not found: %s", local_path)
        return None

    sha = sha256_of_file(local_path)
    phash = phash_of_file(local_path)
    now = datetime.now(timezone.utc)

    # Exact duplicate check (SHA256)
    existing = session.query(ImageModel).filter_by(file_hash=sha).first()
    if existing:
        existing.last_used_date = now.date()
        logger.debug("[cache] Exact duplicate (SHA256): %s", local_path.name)
        return existing

    # Perceptual duplicate check (pHash)
    if phash:
        all_phashes = session.query(ImageModel.phash, ImageModel.id).filter(
            ImageModel.phash.isnot(None)
        ).all()
        for row_phash, row_id in all_phashes:
            if row_phash and are_near_duplicates(phash, row_phash):
                logger.debug(
                    "[cache] Near-duplicate (pHash dist<=%d): %s",
                    PHASH_THRESHOLD, local_path.name,
                )
                return None

    # New image — insert
    import json
    image = ImageModel(
        trend_id=trend_id,
        source_url=source_url,
        local_path=str(local_path),
        file_hash=sha,
        phash=phash,
        dominant_colors=json.dumps(dominant_colors or []),
        is_real_photo=is_real_photo,
        cached_at=now,
        last_used_date=now.date(),
    )
    session.add(image)
    session.flush()
    logger.debug("[cache] Registered: %s (id=%d)", local_path.name, image.id)
    return image


def is_registered(sha256: str, session) -> bool:
    """Check if an image with this SHA256 is already in the DB."""
    from database.models import Image as ImageModel
    return session.query(ImageModel).filter_by(file_hash=sha256).first() is not None


def evict_old_images(session, days: int = EVICTION_DAYS) -> int:
    """
    Delete image files and DB rows for images not accessed in `days` days.
    Returns count of evicted images.
    """
    from database.models import Image as ImageModel
    from datetime import date as date_type

    cutoff = date_type.today() - timedelta(days=days)
    old_images = session.query(ImageModel).filter(
        ImageModel.last_used_date < cutoff
    ).all()

    evicted = 0
    for img in old_images:
        path = Path(img.local_path)
        if path.exists():
            try:
                path.unlink()
                evicted += 1
            except OSError as exc:
                logger.warning("[cache] Could not delete %s: %s", path, exc)
        session.delete(img)

    logger.info("[cache] Evicted %d images older than %d days", evicted, days)
    return evicted


def get_images_for_trend(
    trend_id: int,
    session,
    limit: int = 20,
) -> list:
    """Return Image rows for a trend, ordered by last_accessed_at desc."""
    from database.models import Image as ImageModel
    return (
        session.query(ImageModel)
        .filter_by(trend_id=trend_id)
        .order_by(ImageModel.last_used_date.desc())
        .limit(limit)
        .all()
    )


# ---------------------------------------------------------------------------
# Session-level cross-trend dedup (in-memory set)
# ---------------------------------------------------------------------------

class SessionDeduplicator:
    """
    Tracks image IDs used in the current report build session.
    Prevents the same image appearing in multiple trend sections.
    """

    def __init__(self) -> None:
        self._used_ids: set[int] = set()
        self._used_phashes: set[str] = set()

    def is_used(self, image_id: int, phash: str | None = None) -> bool:
        if image_id in self._used_ids:
            return True
        if phash and phash in self._used_phashes:
            return True
        return False

    def mark_used(self, image_id: int, phash: str | None = None) -> None:
        self._used_ids.add(image_id)
        if phash:
            self._used_phashes.add(phash)

    def reset(self) -> None:
        self._used_ids.clear()
        self._used_phashes.clear()
