"""
Image Selector
==============
Scores and selects the best 9 images per trend for the report 3x3 grid.

Scoring system (5 components, 20 pts each = 100 pts max):

  1. Resolution Score   (0-20)  — image dimensions
  2. Composition Score  (0-20)  — portrait ratio favored; flat-lay = reject
  3. Authority Score    (0-20)  — from config/source_weights.py IMAGE_AUTHORITY
  4. Aesthetic Score    (0-20)  — brightness + sharpness + background cleanliness
  5. Diversity Bonus    (0-20)  — applied post-selection for mix of setting/skin/source/angle

Full score breakdown is logged to stdout AND stored in image_selection_log table
so you can audit why each image was picked or rejected.

Selection algorithm:
  1. Score all candidates (components 1-4)
  2. Reject fatal flags (flat-lay, too small, near-duplicate by pHash)
  3. Sort descending
  4. Pick top image as HERO (grid position 0)
  5. Fill remaining 8 slots enforcing diversity constraints
  6. Apply diversity bonuses, log final scores

Fallback cascade for <6 quality images:
  1. Additional scrape passes for that keyword
  2. E-commerce model shots (ASOS, Net-a-Porter)
  3. YouTube thumbnails (score capped at 60)
  4. Reduce grid to 2x3 if <6; merge sections if <4
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path

from config.source_weights import get_image_authority

logger = logging.getLogger(__name__)

# Grid target
GRID_SIZE = 9
MIN_GRID = 6     # below this: reduce to 2x3
MERGE_THRESHOLD = 4  # below this: merge with related trend

# Caps
YOUTUBE_SCORE_CAP = 60.0
MAX_IMAGES_PER_DOMAIN = 3


# ---------------------------------------------------------------------------
# Score component dataclass
# ---------------------------------------------------------------------------

@dataclass
class ImageScore:
    image_id: int | None
    local_path: Path
    source_url: str
    source_name: str
    width: int
    height: int
    phash: str | None

    res_score: float = 0.0
    comp_score: float = 0.0
    auth_score: float = 0.0
    aesthetic_score: float = 0.0
    diversity_bonus: float = 0.0
    final_score: float = 0.0

    selected: bool = False
    grid_position: int | None = None
    rejection_reason: str = ""

    # Internal helpers
    setting: str = "unknown"    # "indoor" | "outdoor" | "unknown"
    skin_group: str = "unknown" # "light" | "medium" | "deep" | "unknown"
    is_portrait: bool = True


# ---------------------------------------------------------------------------
# Component 1 — Resolution Score (0-20)
# ---------------------------------------------------------------------------

def _resolution_score(width: int, height: int) -> tuple[float, str]:
    """Returns (score, rejection_reason). rejection_reason non-empty = hard reject."""
    min_dim = min(width, height)
    if min_dim < 400:
        return 0.0, f"Too small: {width}x{height}"
    if min_dim >= 800:
        return 20.0, ""
    if min_dim >= 600:
        return 15.0, ""
    return 10.0, ""  # 400-600


# ---------------------------------------------------------------------------
# Component 2 — Composition Score (0-20)
# ---------------------------------------------------------------------------

def _composition_score(
    local_path: Path,
    width: int,
    height: int,
) -> tuple[float, str, bool]:
    """
    Returns (score, rejection_reason, is_portrait).
    Flat-lay detection uses outer 30% border brightness check.
    """
    try:
        import numpy as np
        from PIL import Image as PILImage

        ratio = height / width if width > 0 else 1.0
        is_portrait = height > width

        # Flat-lay detection
        img = PILImage.open(local_path).convert("RGB")
        arr = np.array(img, dtype=np.float32)
        h, w = arr.shape[:2]
        border_w = max(1, w // 3)
        border_h = max(1, h // 3)

        top = arr[:border_h, :, :]
        bottom = arr[h - border_h:, :, :]
        left = arr[border_h:h - border_h, :border_w, :]
        right = arr[border_h:h - border_h, w - border_w:, :]
        border = np.concatenate([
            top.reshape(-1, 3), bottom.reshape(-1, 3),
            left.reshape(-1, 3), right.reshape(-1, 3),
        ])
        near_white = np.all(border > (0.85 * 255), axis=1)
        white_fraction = near_white.sum() / max(1, len(border))

        if white_fraction > 0.85:
            return 0.0, "Flat-lay / white background", is_portrait

        # Aspect ratio scoring
        if 0.62 <= ratio <= 0.80:  # ~2:3 portrait
            return 20.0, "", is_portrait
        if 0.85 <= ratio <= 1.18:  # ~square ±10%
            return 15.0, "", is_portrait
        if ratio > 1.0:            # taller than wide (other portrait)
            return 18.0, "", True
        return 10.0, "", False     # landscape

    except Exception as exc:
        logger.debug("[selector] Composition check failed: %s", exc)
        ratio = height / width if width > 0 else 1.0
        return (18.0 if ratio > 1 else 10.0), "", (height > width)


# ---------------------------------------------------------------------------
# Component 3 — Authority Score (0-20)
# ---------------------------------------------------------------------------

def _authority_score(source_name: str) -> float:
    """Map source name to image authority score 0-20."""
    return float(get_image_authority(source_name))


# ---------------------------------------------------------------------------
# Component 4 — Aesthetic Score (0-20)
# ---------------------------------------------------------------------------

def _aesthetic_score(local_path: Path) -> float:
    """
    Aesthetic score = brightness (0-7) + sharpness (0-7) + bg cleanliness (0-6)
    """
    try:
        import numpy as np
        from PIL import Image as PILImage, ImageFilter

        img = PILImage.open(local_path).convert("RGB")
        arr = np.array(img, dtype=np.float32)

        # Brightness (0-7): L-channel 10th-90th percentile should be 60-200
        gray = img.convert("L")
        gray_arr = np.array(gray, dtype=np.float32)
        p10, p90 = np.percentile(gray_arr, [10, 90])
        if 60 <= p10 and p90 <= 220:
            brightness_pts = 7.0
        elif p10 < 20 or p90 > 240:
            brightness_pts = 0.0
        else:
            brightness_pts = 4.0

        # Sharpness (0-7): Laplacian variance
        lap = gray.filter(ImageFilter.FIND_EDGES)
        lap_arr = np.array(lap, dtype=np.float32)
        lap_var = float(lap_arr.var())
        if lap_var > 500:
            sharpness_pts = 7.0
        elif lap_var > 200:
            sharpness_pts = 4.0
        else:
            sharpness_pts = 1.0

        # Background cleanliness (0-6): low color variance in outer 20% border
        h, w = arr.shape[:2]
        bw = max(1, w // 5)
        bh = max(1, h // 5)
        top = arr[:bh, :, :]
        bottom = arr[h - bh:, :, :]
        left = arr[bh:h - bh, :bw, :]
        right = arr[bh:h - bh, w - bw:, :]
        border = np.concatenate([
            top.reshape(-1, 3), bottom.reshape(-1, 3),
            left.reshape(-1, 3), right.reshape(-1, 3),
        ])
        border_std = float(border.std())
        bg_pts = 6.0 if border_std < 500 else 0.0

        return brightness_pts + sharpness_pts + bg_pts

    except Exception as exc:
        logger.debug("[selector] Aesthetic score failed: %s", exc)
        return 7.0  # neutral default


# ---------------------------------------------------------------------------
# Diversity helpers
# ---------------------------------------------------------------------------

def _detect_setting(local_path: Path) -> str:
    """
    Proxy for indoor/outdoor: warm dominant color temperature = outdoor.
    Returns "indoor" | "outdoor" | "unknown".
    """
    try:
        import numpy as np
        from PIL import Image as PILImage
        img = PILImage.open(local_path).convert("RGB")
        arr = np.array(img, dtype=np.float32)
        mean_r = arr[:, :, 0].mean()
        mean_b = arr[:, :, 2].mean()
        if mean_r > mean_b + 15:
            return "outdoor"
        if mean_b > mean_r + 15:
            return "indoor"
        return "unknown"
    except Exception:
        return "unknown"


def _detect_skin_group(local_path: Path) -> str:
    """
    Rough skin tone group: light / medium / deep.
    Looks at the brightest skin-like pixels in the image center.
    Returns "light" | "medium" | "deep" | "unknown".
    """
    try:
        import numpy as np
        from PIL import Image as PILImage

        img = PILImage.open(local_path).convert("RGB")
        w, h = img.size
        # Center crop — more likely to contain the subject
        center = img.crop((w // 4, h // 6, 3 * w // 4, 5 * h // 6))
        arr = np.array(center, dtype=np.float32)
        r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]

        # Skin hue mask: R > G > B, with reasonable ranges
        skin_mask = (r > 60) & (g > 40) & (b > 20) & (r > g) & (g > b) & (r - b < 180)
        if skin_mask.sum() < 100:
            return "unknown"

        brightness = arr[skin_mask, :].mean(axis=1).mean()
        if brightness > 180:
            return "light"
        if brightness > 110:
            return "medium"
        return "deep"
    except Exception:
        return "unknown"


def _source_domain(source_url: str) -> str:
    from urllib.parse import urlparse
    return urlparse(source_url).netloc.lower().replace("www.", "")


# ---------------------------------------------------------------------------
# Main scoring function
# ---------------------------------------------------------------------------

def score_image(img_data: dict) -> ImageScore:
    """
    Score a single image candidate.

    img_data must contain:
        local_path (Path or str)
        source_url  (str)
        source_name (str)
        width       (int)
        height      (int)
        phash       (str | None)
        image_id    (int | None)
    """
    local_path = Path(img_data["local_path"])
    source_name = img_data.get("source_name", "unknown")
    width = int(img_data.get("width", 0))
    height = int(img_data.get("height", 0))

    score = ImageScore(
        image_id=img_data.get("image_id"),
        local_path=local_path,
        source_url=img_data.get("source_url", ""),
        source_name=source_name,
        width=width,
        height=height,
        phash=img_data.get("phash"),
    )

    # Component 1: Resolution
    res, reject = _resolution_score(width, height)
    if reject:
        score.rejection_reason = reject
        return score
    score.res_score = res

    # Component 2: Composition
    comp, reject, is_portrait = _composition_score(local_path, width, height)
    if reject:
        score.rejection_reason = reject
        return score
    score.comp_score = comp
    score.is_portrait = is_portrait

    # Component 3: Authority
    score.auth_score = _authority_score(source_name)

    # Component 4: Aesthetic
    score.aesthetic_score = _aesthetic_score(local_path)

    # Pre-compute diversity helpers
    score.setting = _detect_setting(local_path)
    score.skin_group = _detect_skin_group(local_path)

    # Base score (no diversity bonus yet)
    base = score.res_score + score.comp_score + score.auth_score + score.aesthetic_score

    # Cap YouTube thumbnails
    if source_name in ("youtube", "youtube_scraper"):
        base = min(base, YOUTUBE_SCORE_CAP)

    score.final_score = base
    return score


# ---------------------------------------------------------------------------
# Diversity bonus computation
# ---------------------------------------------------------------------------

def _compute_diversity_bonus(selected: list[ImageScore]) -> list[ImageScore]:
    """
    Apply diversity bonus (0-20 pts total, 4 criteria × 5 pts each)
    to the already-selected images and update their final_score.

    Criteria:
    1. ≥2 different settings (indoor vs outdoor) → +5 each qualifying image
    2. ≥2 different skin tone groups → +5 each qualifying image
    3. No two images from same source domain → +5 each qualifying image
    4. Mix of portrait and landscape → +5 each qualifying image
    """
    if not selected:
        return selected

    settings = [s.setting for s in selected]
    skin_groups = [s.skin_group for s in selected]
    domains = [_source_domain(s.source_url) for s in selected]
    orientations = ["portrait" if s.is_portrait else "landscape" for s in selected]

    has_setting_mix = len(set(s for s in settings if s != "unknown")) >= 2
    has_skin_mix = len(set(g for g in skin_groups if g != "unknown")) >= 2
    all_unique_domains = len(domains) == len(set(domains))
    has_orientation_mix = "portrait" in orientations and "landscape" in orientations

    for img in selected:
        bonus = 0.0
        if has_setting_mix and img.setting != "unknown":
            bonus += 5.0
        if has_skin_mix and img.skin_group != "unknown":
            bonus += 5.0
        if all_unique_domains:
            bonus += 5.0
        if has_orientation_mix:
            bonus += 5.0
        img.diversity_bonus = bonus
        img.final_score = min(100.0, img.final_score + bonus)

    return selected


# ---------------------------------------------------------------------------
# Selection algorithm
# ---------------------------------------------------------------------------

def select_images(
    candidates: list[dict],
    trend_id: int | None = None,
    report_id: int | None = None,
    session=None,
    deduplicator=None,
    target: int = GRID_SIZE,
) -> list[ImageScore]:
    """
    Select the best images for a trend grid.

    Args:
        candidates   — list of image dicts (local_path, source_url, source_name,
                       width, height, phash, image_id)
        trend_id     — for logging to image_selection_log
        report_id    — for logging to image_selection_log
        session      — SQLAlchemy session (for logging)
        deduplicator — SessionDeduplicator instance for cross-trend dedup
        target       — target grid size (default 9)

    Returns list of selected ImageScore objects (length may be < target if
    insufficient quality images available).
    """
    if not candidates:
        return []

    # Score all candidates
    all_scores: list[ImageScore] = []
    for c in candidates:
        s = score_image(c)
        all_scores.append(s)

    # Separate valid from rejected
    valid = [s for s in all_scores if not s.rejection_reason]
    rejected = [s for s in all_scores if s.rejection_reason]

    logger.info(
        "[selector] trend=%s: %d candidates, %d valid, %d rejected",
        trend_id, len(candidates), len(valid), len(rejected),
    )

    # Sort valid by score descending
    valid.sort(key=lambda s: s.final_score, reverse=True)

    # Selection with diversity constraints
    selected: list[ImageScore] = []
    domain_count: dict[str, int] = {}

    for img in valid:
        if len(selected) >= target:
            break

        # Cross-trend dedup
        if deduplicator and img.image_id:
            if deduplicator.is_used(img.image_id, img.phash):
                img.rejection_reason = "Cross-trend duplicate"
                continue

        # Max 3 from same domain
        domain = _source_domain(img.source_url)
        if domain_count.get(domain, 0) >= MAX_IMAGES_PER_DOMAIN:
            img.rejection_reason = f"Domain cap reached: {domain}"
            continue

        # Select this image
        img.selected = True
        img.grid_position = len(selected)
        domain_count[domain] = domain_count.get(domain, 0) + 1
        selected.append(img)

        if deduplicator and img.image_id:
            deduplicator.mark_used(img.image_id, img.phash)

    # Apply diversity bonuses
    selected = _compute_diversity_bonus(selected)

    # Log to DB if session provided
    if session and (trend_id or report_id):
        _log_selections(all_scores, selected, trend_id, report_id, session)

    # Fallback messaging
    if len(selected) < MIN_GRID:
        logger.warning(
            "[selector] trend=%s: only %d images selected (< %d). "
            "Consider running additional scrapes for this keyword.",
            trend_id, len(selected), MIN_GRID,
        )
    elif len(selected) < target:
        logger.info(
            "[selector] trend=%s: %d/%d images selected (grid will be smaller)",
            trend_id, len(selected), target,
        )
    else:
        logger.info(
            "[selector] trend=%s: %d images selected. "
            "Top score=%.1f, diversity_bonus=%.1f",
            trend_id, len(selected),
            selected[0].final_score if selected else 0,
            selected[0].diversity_bonus if selected else 0,
        )

    return selected


# ---------------------------------------------------------------------------
# DB logging
# ---------------------------------------------------------------------------

def _log_selections(
    all_scores: list[ImageScore],
    selected: list[ImageScore],
    trend_id: int | None,
    report_id: int | None,
    session,
) -> None:
    """Write full score breakdown to image_selection_log table."""
    from database.models import ImageSelectionLog
    from datetime import datetime, timezone

    selected_ids = {s.image_id for s in selected if s.image_id}

    for s in all_scores:
        log = ImageSelectionLog(
            report_id=report_id,
            trend_id=trend_id,
            image_id=s.image_id,
            res_score=s.res_score,
            comp_score=s.comp_score,
            auth_score=s.auth_score,
            aesthetic_score=s.aesthetic_score,
            diversity_bonus=s.diversity_bonus,
            final_score=s.final_score,
            selected=s.image_id in selected_ids if s.image_id else False,
            grid_position=s.grid_position,
            rejection_reason=s.rejection_reason or None,
            logged_at=datetime.now(timezone.utc),
        )
        session.add(log)

    logger.debug("[selector] Logged %d image scores to image_selection_log", len(all_scores))


# ---------------------------------------------------------------------------
# Skin type image selection (for skin_type_guide section)
# ---------------------------------------------------------------------------

def select_for_skin_type(
    candidates: list[dict],
    target_skin_group: str,
    count: int = 3,
) -> list[ImageScore]:
    """
    Select images that match a target skin group for the skin type guide section.
    Falls back to best-scored images if not enough skin-group matches.
    """
    scored = [score_image(c) for c in candidates]
    valid = [s for s in scored if not s.rejection_reason]
    valid.sort(key=lambda s: s.final_score, reverse=True)

    # Prefer matching skin group
    matching = [s for s in valid if s.skin_group == target_skin_group]
    others = [s for s in valid if s.skin_group != target_skin_group]

    result = (matching + others)[:count]
    for i, s in enumerate(result):
        s.selected = True
        s.grid_position = i

    return result
