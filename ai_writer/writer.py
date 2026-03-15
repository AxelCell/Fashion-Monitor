"""
AI Writer
=========
Fills prompt templates and calls AIProvider to generate fashion copy.

Prompt types:
  - trend_description  — 2-3 sentence editorial for each trend
  - color_pairing      — 1 sentence how-to-wear for a palette color
  - skin_type_styling  — 1 sentence styling tip per skin type per color
  - prediction         — 1-2 sentence forecast for emerging/rising trends
  - fading_note        — 1 sentence for declining trends

Rate limiting: 2s between calls (Groq free tier limit).
Fallback: returns template placeholder text if AI unavailable.
Results cached in DB (ai_description column on TrendScore, ai_pairing_note on ColorPalette).
"""
from __future__ import annotations

import logging
import time
from pathlib import Path

logger = logging.getLogger(__name__)

_PROMPTS_DIR = Path(__file__).parent / "prompts"
_RATE_LIMIT_SECS = 2.0


def _load_prompt(name: str) -> str:
    """Load a prompt template from the prompts/ directory."""
    path = _PROMPTS_DIR / f"{name}.txt"
    if not path.exists():
        raise FileNotFoundError(f"Prompt not found: {path}")
    return path.read_text(encoding="utf-8")


def _fill(template: str, **kwargs) -> str:
    """Fill a prompt template with keyword arguments."""
    text = template
    for key, value in kwargs.items():
        text = text.replace(f"{{{key}}}", str(value))
    return text


def _call_ai(prompt: str, max_tokens: int = 150) -> str:
    """Call AIProvider and return generated text."""
    from config.ai_provider import ai
    return ai.generate(prompt, max_tokens=max_tokens)


# ---------------------------------------------------------------------------
# Public writer functions
# ---------------------------------------------------------------------------

def write_trend_description(trend: dict) -> str:
    """
    Generate editorial description for a trend.
    trend dict must have: keyword, category, lifecycle_stage, score,
                          gender_segment, sources (list)
    """
    template = _load_prompt("trend_description")
    prompt = _fill(
        template,
        keyword=trend.get("keyword", ""),
        category=trend.get("category", ""),
        lifecycle_stage=trend.get("lifecycle_stage", ""),
        score=round(trend.get("final_score", 0), 1),
        gender_segment=trend.get("gender_segment", ""),
        sources=", ".join(trend.get("sources", [])[:4]),
    )
    result = _call_ai(prompt, max_tokens=120)
    time.sleep(_RATE_LIMIT_SECS)
    return result


def write_color_pairing(color: dict, season: str = "this season") -> str:
    """
    Generate one-sentence color pairing note.
    color dict must have: color_name, hex_code, related_trends (list)
    """
    template = _load_prompt("color_pairing")
    prompt = _fill(
        template,
        color_name=color.get("color_name", ""),
        hex_code=color.get("hex_code", ""),
        season=season,
        related_trends=", ".join(color.get("trend_keywords", [])[:3]),
    )
    result = _call_ai(prompt, max_tokens=60)
    time.sleep(_RATE_LIMIT_SECS)
    return result


def write_skin_type_styling(
    skin_type_display: str,
    color_name: str,
    hex_code: str,
) -> str:
    """Generate one-sentence skin type styling tip."""
    template = _load_prompt("skin_type_styling")
    prompt = _fill(
        template,
        skin_type_display=skin_type_display,
        color_name=color_name,
        hex_code=hex_code,
    )
    result = _call_ai(prompt, max_tokens=50)
    time.sleep(_RATE_LIMIT_SECS)
    return result


def write_prediction(trend: dict) -> str:
    """Generate 1-2 sentence trend prediction."""
    template = _load_prompt("prediction")
    prompt = _fill(
        template,
        keyword=trend.get("keyword", ""),
        score=round(trend.get("final_score", 0), 1),
        lifecycle_stage=trend.get("lifecycle_stage", ""),
        velocity=round(trend.get("velocity", 0), 3),
        category=trend.get("category", ""),
    )
    result = _call_ai(prompt, max_tokens=80)
    time.sleep(_RATE_LIMIT_SECS)
    return result


def write_fading_note(trend: dict) -> str:
    """Generate one-sentence fading note for a declining trend."""
    template = _load_prompt("fading_note")
    prompt = _fill(
        template,
        keyword=trend.get("keyword", ""),
        score=round(trend.get("final_score", 0), 1),
        velocity=round(trend.get("velocity", 0), 3),
        category=trend.get("category", ""),
    )
    result = _call_ai(prompt, max_tokens=60)
    time.sleep(_RATE_LIMIT_SECS)
    return result


def write_all_for_report(
    trends: list[dict],
    palette_colors: list[dict],
    skin_matches: dict,
    season: str = "this season",
) -> dict:
    """
    Generate all AI copy needed for a report in one pass.

    Returns dict:
        {
          trend_descriptions: {keyword: text},
          color_pairings: {hex_code: text},
          skin_styling: {skin_type: {hex_code: text}},
          predictions: {keyword: text},
          fading_notes: {keyword: text},
        }
    """
    from analysis.lifecycle_classifier import LifecycleStage
    from analysis.skin_type_matcher import SKIN_TYPE_DISPLAY

    output = {
        "trend_descriptions": {},
        "color_pairings": {},
        "skin_styling": {},
        "predictions": {},
        "fading_notes": {},
    }

    reportable_trends = [
        t for t in trends
        if t.get("lifecycle_stage") in ("Peak", "Rising", "Emerging")
    ]
    declining_trends = [
        t for t in trends
        if t.get("lifecycle_stage") == "Declining"
    ]

    logger.info("[writer] Generating AI copy for %d trends, %d colors, %d skin types",
                len(reportable_trends), len(palette_colors), len(skin_matches))

    # Trend descriptions
    for trend in reportable_trends:
        kw = trend.get("keyword", "")
        try:
            output["trend_descriptions"][kw] = write_trend_description(trend)
        except Exception as exc:
            logger.warning("[writer] trend_description failed for %s: %s", kw, exc)
            output["trend_descriptions"][kw] = f"{kw.title()} is trending this season."

    # Color pairings
    for color in palette_colors:
        hex_code = color.get("hex_code", "")
        try:
            output["color_pairings"][hex_code] = write_color_pairing(color, season)
        except Exception as exc:
            logger.warning("[writer] color_pairing failed for %s: %s", hex_code, exc)
            output["color_pairings"][hex_code] = f"Style {color.get('color_name', '')} head-to-toe for a modern monochrome look."

    # Skin type styling
    for skin_type, matches in skin_matches.items():
        display = SKIN_TYPE_DISPLAY.get(skin_type, skin_type)
        output["skin_styling"][skin_type] = {}
        for match in matches[:3]:
            try:
                tip = write_skin_type_styling(display, match.color_name, match.hex_color)
                output["skin_styling"][skin_type][match.hex_color] = tip
            except Exception as exc:
                logger.warning("[writer] skin_styling failed %s/%s: %s",
                               skin_type, match.hex_color, exc)
                output["skin_styling"][skin_type][match.hex_color] = (
                    f"Wear {match.color_name} close to the face for a flattering effect."
                )

    # Predictions (top 5 rising/emerging)
    for trend in sorted(reportable_trends,
                        key=lambda t: t.get("velocity", 0), reverse=True)[:5]:
        kw = trend.get("keyword", "")
        try:
            output["predictions"][kw] = write_prediction(trend)
        except Exception as exc:
            logger.warning("[writer] prediction failed for %s: %s", kw, exc)
            output["predictions"][kw] = f"Expect {kw.title()} to grow further over the coming weeks."

    # Fading notes (top 5 declining)
    for trend in declining_trends[:5]:
        kw = trend.get("keyword", "")
        try:
            output["fading_notes"][kw] = write_fading_note(trend)
        except Exception as exc:
            logger.warning("[writer] fading_note failed for %s: %s", kw, exc)
            output["fading_notes"][kw] = f"{kw.title()} is giving way to fresher alternatives."

    logger.info("[writer] AI copy generation complete")
    return output
