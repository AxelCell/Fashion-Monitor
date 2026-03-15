"""
Trend Card Generator
====================
Generates 1080x1080px shareable trend cards using Pillow.
Each card: 3x3 image collage + trend name + score badge + lifecycle label + logo.
Saved to .tmp/trend_cards/<slug>.jpg
"""
from __future__ import annotations

import logging
from pathlib import Path

from config.settings import config

logger = logging.getLogger(__name__)

CARD_SIZE = 1080
CELL_SIZE = 356          # 3 cells + 2x4px gaps ≈ 1080
GAP = 4
BADGE_HEIGHT = 100       # bottom overlay bar
LOGO_HEIGHT = 32
FONT_SIZE_TITLE = 52
FONT_SIZE_BADGE = 22
FONT_SIZE_LABEL = 18
BACKGROUND = (255, 255, 255)
BLACK = (10, 10, 10)
WHITE = (255, 255, 255)
GRAY = (115, 115, 115)

_BRAND_LOGO = config.BASE_DIR / "brand_assets" / "Logo.png"
_OUTPUT_DIR = config.BASE_DIR / ".tmp" / "trend_cards"


def generate_trend_card(
    trend_name: str,
    trend_slug: str,
    score: float,
    lifecycle_stage: str,
    image_paths: list[Path],
) -> Path | None:
    """
    Generate a 1080x1080 trend card.

    Args:
        trend_name     — display name (e.g. "Quiet Luxury")
        trend_slug     — slug for filename
        score          — 0-100 score
        lifecycle_stage — "Emerging" | "Rising" | "Peak" | "Declining"
        image_paths    — list of up to 9 processed image paths

    Returns Path to saved card, or None on error.
    """
    try:
        from PIL import Image as PILImage, ImageDraw, ImageFont
    except ImportError:
        logger.error("Pillow not installed")
        return None

    _OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = _OUTPUT_DIR / f"{trend_slug}.jpg"

    # --- Canvas ---
    canvas = PILImage.new("RGB", (CARD_SIZE, CARD_SIZE), color=BACKGROUND)
    draw = ImageDraw.Draw(canvas)

    # --- 3x3 image collage (top 980px, bottom 100px for text) ---
    grid_height = CARD_SIZE - BADGE_HEIGHT
    cell_h = (grid_height - 2 * GAP) // 3
    cell_w = (CARD_SIZE - 2 * GAP) // 3

    for idx, img_path in enumerate(image_paths[:9]):
        col = idx % 3
        row = idx // 3
        x = col * (cell_w + GAP)
        y = row * (cell_h + GAP)

        try:
            cell = PILImage.open(img_path).convert("RGB")
            cell = cell.resize((cell_w, cell_h), getattr(PILImage, 'Resampling', PILImage).LANCZOS)
            canvas.paste(cell, (x, y))
        except Exception as exc:
            logger.debug("[card] Could not load image %s: %s", img_path, exc)
            # Draw gray placeholder
            draw.rectangle([x, y, x + cell_w, y + cell_h], fill=(220, 220, 220))

    # --- Bottom text bar ---
    bar_y = grid_height
    draw.rectangle([0, bar_y, CARD_SIZE, CARD_SIZE], fill=BLACK)

    # Trend name
    try:
        font_title = ImageFont.truetype("arial.ttf", FONT_SIZE_TITLE)
        font_badge = ImageFont.truetype("arial.ttf", FONT_SIZE_BADGE)
        font_label = ImageFont.truetype("arial.ttf", FONT_SIZE_LABEL)
    except Exception:
        font_title = ImageFont.load_default()
        font_badge = font_title
        font_label = font_title

    # Title
    draw.text((24, bar_y + 12), trend_name.upper(), font=font_title, fill=WHITE)

    # Score badge (right side)
    badge_text = f"{score:.0f}/100"
    draw.text((CARD_SIZE - 110, bar_y + 16), badge_text, font=font_badge, fill=WHITE)

    # Lifecycle label (bottom left)
    draw.text((24, bar_y + 68), lifecycle_stage.upper(), font=font_label, fill=GRAY)

    # Logo (bottom right)
    if _BRAND_LOGO.exists():
        try:
            logo = PILImage.open(_BRAND_LOGO).convert("RGBA")
            logo_w = int(logo.width * (LOGO_HEIGHT / logo.height))
            logo = logo.resize((logo_w, LOGO_HEIGHT), getattr(PILImage, 'Resampling', PILImage).LANCZOS)
            logo_x = CARD_SIZE - logo_w - 16
            logo_y = bar_y + BADGE_HEIGHT - LOGO_HEIGHT - 10
            # Paste with alpha
            canvas.paste(logo, (logo_x, logo_y), mask=logo.split()[3] if logo.mode == "RGBA" else None)
        except Exception as exc:
            logger.debug("[card] Logo paste failed: %s", exc)

    canvas.save(out_path, format="JPEG", quality=90)
    logger.info("[card] Saved trend card: %s", out_path.name)
    return out_path


def generate_all_trend_cards(trends: list[dict], session) -> dict[str, Path]:
    """
    Generate cards for all reportable trends.

    trends — list of trend dicts with trend_id, slug, display_name, final_score, lifecycle_stage
    Returns {slug: card_path} dict.
    """
    from database.models import Image as ImageModel

    results = {}
    for trend in trends:
        if trend.get("lifecycle_stage") == "Declining":
            continue  # No cards for fading trends

        trend_id = trend.get("trend_id")
        slug = trend.get("slug", "")
        if not slug:
            continue

        # Load image paths
        img_rows = (
            session.query(ImageModel)
            .filter_by(trend_id=trend_id)
            .limit(9)
            .all()
        ) if trend_id else []
        image_paths = [Path(img.local_path) for img in img_rows if img.local_path and Path(img.local_path).exists()]

        card_path = generate_trend_card(
            trend_name=trend.get("display_name", slug),
            trend_slug=slug,
            score=trend.get("final_score", 0),
            lifecycle_stage=trend.get("lifecycle_stage", ""),
            image_paths=image_paths,
        )
        if card_path:
            results[slug] = card_path

    logger.info("[card] Generated %d trend cards", len(results))
    return results
