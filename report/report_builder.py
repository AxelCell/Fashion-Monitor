"""
Report Builder
==============
Single-pass data assembly: pulls everything from the DB + AI writer
into a single `report_context` dict that all output formats consume.

report_context keys:
  report_title, issue_number, season_label, report_date, trend_count, source_count
  logo_src (base64 data URI)
  cover_images (list of base64 image srcs)
  womenswear_trends, menswear_trends, unisex_trends, accessory_trends
  fading_trends
  palette_colors
  skin_guide  {skin_type: {display_name, colors, images, styling_tip}}
  predictions (list)
  css, print_css
"""
from __future__ import annotations

import base64
import json
import logging
from datetime import date
from pathlib import Path

from config.settings import config

logger = logging.getLogger(__name__)

_BRAND_LOGO = config.BASE_DIR / "brand_assets" / "Logo.png"
_CSS_PATH = Path(__file__).parent / "static" / "report.css"
_PRINT_CSS_PATH = Path(__file__).parent / "static" / "print.css"


def _load_css() -> tuple[str, str]:
    css = _CSS_PATH.read_text(encoding="utf-8") if _CSS_PATH.exists() else ""
    print_css = _PRINT_CSS_PATH.read_text(encoding="utf-8") if _PRINT_CSS_PATH.exists() else ""
    return css, print_css


def _img_to_b64(path: Path) -> str:
    """Convert local image to base64 data URI for embedding."""
    if not path or not Path(path).exists():
        return ""
    try:
        data = Path(path).read_bytes()
        ext = Path(path).suffix.lower().lstrip(".")
        mime = {"jpg": "jpeg", "jpeg": "jpeg", "png": "png", "webp": "webp"}.get(ext, "jpeg")
        return f"data:image/{mime};base64,{base64.b64encode(data).decode()}"
    except Exception:
        return ""


def _season_label(report_date: date) -> str:
    m = report_date.month
    if m in (3, 4, 5):   return "Spring"
    if m in (6, 7, 8):   return "Summer"
    if m in (9, 10, 11): return "Autumn"
    return "Winter"


def build_report_context(
    session,
    report_id: int | None = None,
    ai_copy: dict | None = None,
    skin_matches: dict | None = None,
) -> dict:
    """
    Assemble the full report_context dict from DB data.

    Args:
        session   — SQLAlchemy session
        report_id — optional, used to pull report-specific data
        ai_copy   — output of ai_writer.write_all_for_report()
        skin_matches — output of skin_type_matcher.match_all_skin_types()
    """
    from database.models import Trend, TrendScore, Report, ColorPalette, Image
    from analysis.lifecycle_classifier import LifecycleStage
    from analysis.skin_type_matcher import SKIN_TYPE_DISPLAY, SKIN_TYPES

    today = date.today()
    ai_copy = ai_copy or {}

    # --- Load report meta ---
    report_row = session.query(Report).filter_by(id=report_id).first() if report_id else None
    issue_number = int(config.ISSUE_NUMBER)
    season = _season_label(today)

    # --- Load all scored trends for today ---
    trends_raw = _load_top_trends(session)

    # --- Build trend dicts ---
    womenswear, menswear, unisex, accessories, fading = [], [], [], [], []
    all_image_srcs = []

    for t in trends_raw:
        td = _build_trend_dict(t, session, ai_copy)
        all_image_srcs.extend(td["image_srcs"])

        lifecycle = t.get("lifecycle_stage", "")
        if lifecycle == "Declining":
            td["fading_note"] = ai_copy.get("fading_notes", {}).get(t["keyword"], "")
            fading.append(td)
        else:
            gender = t.get("gender_segment", "unisex")
            cat = t.get("category", "")
            if cat == "Accessories":
                accessories.append(td)
            elif gender == "womenswear":
                womenswear.append(td)
            elif gender == "menswear":
                menswear.append(td)
            else:
                unisex.append(td)

    # --- Palette colors ---
    palette_colors = _load_palette_colors(session, report_id, ai_copy)

    # --- Skin type guide ---
    skin_guide = _build_skin_guide(skin_matches or {}, session, ai_copy)

    # --- Cover images ---
    cover_images = all_image_srcs[:6]

    # --- Predictions ---
    predictions = []
    for t in trends_raw:
        if t.get("lifecycle_stage") in ("Rising", "Emerging"):
            td = _build_trend_dict(t, session, ai_copy)
            td["prediction_text"] = ai_copy.get("predictions", {}).get(t["keyword"], "")
            predictions.append(td)
    predictions = predictions[:5]

    css, print_css = _load_css()

    return {
        "report_title": "Fashion Report",
        "issue_number": issue_number,
        "season_label": f"{season} {today.year}",
        "report_date": today.strftime("%B %Y"),
        "trend_count": len(trends_raw),
        "source_count": 13,  # total configured scrapers
        "logo_src": _img_to_b64(_BRAND_LOGO),
        "cover_images": cover_images,
        "womenswear_trends": womenswear,
        "menswear_trends": menswear,
        "unisex_trends": unisex,
        "accessory_trends": accessories,
        "fading_trends": fading[:6],
        "palette_colors": palette_colors,
        "skin_guide": skin_guide,
        "predictions": predictions,
        "css": css,
        "print_css": print_css,
        "print_mode": False,
    }


def _load_top_trends(session) -> list[dict]:
    """Load today's top scored trends from DB."""
    from database.models import Trend, TrendScore
    from sqlalchemy import func

    today = date.today()
    rows = (
        session.query(Trend, TrendScore)
        .join(TrendScore, TrendScore.trend_id == Trend.id)
        .filter(TrendScore.score_date == today)
        .order_by(TrendScore.raw_score.desc())
        .all()
    )

    # Fallback: most recent scores if today has none
    if not rows:
        latest = session.query(func.max(TrendScore.score_date)).scalar()
        if latest:
            rows = (
                session.query(Trend, TrendScore)
                .join(TrendScore, TrendScore.trend_id == Trend.id)
                .filter(TrendScore.score_date == latest)
                .order_by(TrendScore.raw_score.desc())
                .all()
            )

    result = []
    for trend, score in rows:
        result.append({
            "trend_id": trend.id,
            "keyword": trend.slug.replace("-", " "),
            "slug": trend.slug,
            "display_name": trend.display_name,
            "category": trend.category,
            "gender_segment": trend.gender_segment,
            "lifecycle_stage": score.lifecycle_stage,
            "final_score": score.raw_score,
            "velocity": score.velocity_score or 0.0,
        })
    return result


def _build_trend_dict(t: dict, session, ai_copy: dict) -> dict:
    """Build a full trend dict including image srcs and AI copy."""
    from database.models import Image as ImageModel

    kw = t.get("keyword", "")
    trend_id = t.get("trend_id")

    # Load image local paths → base64 srcs
    images = []
    if trend_id:
        img_rows = (
            session.query(ImageModel)
            .filter_by(trend_id=trend_id)
            .limit(9)
            .all()
        )
        images = [_img_to_b64(Path(img.local_path)) for img in img_rows if img.local_path]

    return {
        **t,
        "image_srcs": [s for s in images if s],
        "description": ai_copy.get("trend_descriptions", {}).get(kw, ""),
    }


def _load_palette_colors(session, report_id, ai_copy: dict) -> list[dict]:
    """Load color palette from DB, enriched with AI pairing notes."""
    from database.models import ColorPalette

    if report_id:
        rows = (
            session.query(ColorPalette)
            .filter_by(report_id=report_id)
            .order_by(ColorPalette.palette_rank)
            .all()
        )
    else:
        rows = session.query(ColorPalette).order_by(ColorPalette.palette_rank).limit(12).all()

    result = []
    for row in rows:
        trend_ids = []
        try:
            trend_ids = json.loads(row.trend_ids) if row.trend_ids else []
        except Exception:
            pass

        pairing_note = (
            row.ai_pairing_note
            or ai_copy.get("color_pairings", {}).get(row.hex_code, "")
        )
        result.append({
            "hex_code": row.hex_code,
            "color_name": row.color_name,
            "palette_rank": row.palette_rank,
            "trend_ids": trend_ids,
            "ai_pairing_note": pairing_note,
        })
    return result


def _build_skin_guide(skin_matches: dict, session, ai_copy: dict) -> dict:
    """Build skin guide context from skin_matches output."""
    from analysis.skin_type_matcher import SKIN_TYPE_DISPLAY, SKIN_TYPES
    from database.models import Image as ImageModel

    guide = {}
    for skin_type in SKIN_TYPES:
        matches = skin_matches.get(skin_type, [])
        if not matches:
            continue

        skin_tips = ai_copy.get("skin_styling", {}).get(skin_type, {})
        # Use first tip available
        styling_tip = next(iter(skin_tips.values()), "") if skin_tips else ""

        # Get images from matching skin group (placeholder: use first trend images)
        images = []
        for match in matches[:2]:
            pass  # image_selector.select_for_skin_type handles this in full run

        guide[skin_type] = {
            "display_name": SKIN_TYPE_DISPLAY.get(skin_type, skin_type),
            "colors": [
                {
                    "hex_color": m.hex_color,
                    "color_name": m.color_name,
                    "styling_tip": skin_tips.get(m.hex_color, ""),
                }
                for m in matches
            ],
            "images": images,
            "styling_tip": styling_tip,
        }
    return guide
