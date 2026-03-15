"""
Skin Type Color Matcher
=======================
Maps trending colors to the 8 skin type segments using HSL color theory.

Skin types:
  fair_cool | fair_warm | medium_cool | medium_warm | medium_olive
  deep_cool | deep_warm | deep_neutral

Algorithm:
  Step 1 — Each skin type has HSL flattering zones and avoid zones
  Step 2 — For each trending color: compute affinity score 0-1
  Step 3 — Apply -0.5 penalty if color falls in avoid zone
  Step 4 — final_score = affinity * trend_score_of_source
  Step 5 — Select top 5-6 per skin type; ensure >=3 from top-10 trends
  Step 6 — AI styling line cached in DB per skin type
"""
from __future__ import annotations

import logging
from dataclasses import dataclass

logger = logging.getLogger(__name__)

SKIN_TYPES = [
    "fair_cool", "fair_warm", "medium_cool", "medium_warm",
    "medium_olive", "deep_cool", "deep_warm", "deep_neutral",
]

SKIN_TYPE_DISPLAY = {
    "fair_cool": "Fair & Cool",
    "fair_warm": "Fair & Warm",
    "medium_cool": "Medium & Cool",
    "medium_warm": "Medium & Warm",
    "medium_olive": "Medium Olive",
    "deep_cool": "Deep & Cool",
    "deep_warm": "Deep & Warm",
    "deep_neutral": "Deep & Neutral",
}

# ---------------------------------------------------------------------------
# HSL flattering and avoid zones per skin type
# Each zone: (hue_min, hue_max, sat_min, sat_max, light_min, light_max)
# None values mean "any"
# ---------------------------------------------------------------------------

_FLATTERING: dict[str, list[dict]] = {
    "fair_cool": [
        {"h": (190, 260), "s": (20, 100), "l": (30, 80)},   # blues
        {"h": (280, 340), "s": (15, 70), "l": (40, 80)},    # lavender/cool pink
        {"h": (0, 0), "s": (0, 15), "l": (55, 85)},         # cool grays
        {"h": (200, 230), "s": (10, 40), "l": (50, 90)},    # powder blue
    ],
    "fair_warm": [
        {"h": (15, 45), "s": (30, 80), "l": (60, 85)},      # peach/coral
        {"h": (30, 55), "s": (40, 90), "l": (45, 70)},      # camel/warm gold
        {"h": (0, 20), "s": (20, 60), "l": (70, 90)},       # blush
        {"h": (20, 50), "s": (10, 40), "l": (75, 95)},      # warm white/cream
    ],
    "medium_cool": [
        {"h": (200, 260), "s": (30, 80), "l": (30, 65)},    # cobalt/teal
        {"h": (280, 340), "s": (20, 60), "l": (35, 65)},    # berry/wine
        {"h": (0, 15), "s": (50, 90), "l": (25, 50)},       # burgundy/deep red
        {"h": (165, 210), "s": (20, 60), "l": (30, 60)},    # emerald/forest
    ],
    "medium_warm": [
        {"h": (15, 50), "s": (50, 100), "l": (35, 65)},     # terracotta/rust
        {"h": (30, 65), "s": (60, 100), "l": (30, 55)},     # mustard/ochre
        {"h": (350, 360), "s": (50, 80), "l": (30, 55)},    # deep coral/tomato
        {"h": (25, 45), "s": (30, 70), "l": (55, 75)},      # warm nude/sand
    ],
    "medium_olive": [
        {"h": (70, 150), "s": (25, 70), "l": (25, 55)},     # olive/forest green
        {"h": (30, 60), "s": (40, 80), "l": (30, 55)},      # warm brown/camel
        {"h": (15, 40), "s": (50, 90), "l": (35, 60)},      # rust/terracotta
        {"h": (190, 230), "s": (30, 70), "l": (30, 55)},    # teal/dark teal
    ],
    "deep_cool": [
        {"h": (195, 255), "s": (40, 100), "l": (25, 60)},   # cobalt/electric blue
        {"h": (280, 330), "s": (30, 80), "l": (20, 55)},    # plum/violet
        {"h": (0, 15), "s": (60, 100), "l": (20, 45)},      # deep red/burgundy
        {"h": (0, 0), "s": (0, 20), "l": (10, 30)},         # charcoal/black
    ],
    "deep_warm": [
        {"h": (15, 50), "s": (60, 100), "l": (25, 55)},     # burnt orange/rust
        {"h": (30, 60), "s": (50, 100), "l": (20, 45)},     # chocolate/caramel
        {"h": (60, 100), "s": (40, 80), "l": (20, 45)},     # olive/forest
        {"h": (350, 360), "s": (70, 100), "l": (20, 40)},   # deep crimson
    ],
    "deep_neutral": [
        {"h": (0, 360), "s": (0, 25), "l": (10, 40)},       # any dark neutral
        {"h": (15, 50), "s": (30, 70), "l": (30, 55)},      # warm earth tones
        {"h": (195, 240), "s": (30, 70), "l": (25, 50)},    # deep teal/navy
        {"h": (290, 340), "s": (30, 70), "l": (20, 45)},    # plum/deep berry
    ],
}

_AVOID: dict[str, list[dict]] = {
    "fair_cool": [
        {"h": (15, 45), "s": (40, 100), "l": (30, 65)},    # orange/mustard
    ],
    "fair_warm": [
        {"h": (190, 260), "s": (40, 100), "l": (50, 80)},  # icy blues
        {"h": (300, 340), "s": (30, 80), "l": (60, 85)},   # cool pinks
    ],
    "medium_cool": [
        {"h": (25, 55), "s": (50, 100), "l": (45, 70)},    # orange/coral
    ],
    "medium_warm": [
        {"h": (195, 255), "s": (50, 100), "l": (50, 80)},  # icy blue
    ],
    "medium_olive": [
        {"h": (300, 345), "s": (30, 80), "l": (55, 85)},   # bubblegum pink
        {"h": (0, 0), "s": (0, 15), "l": (75, 95)},        # stark white
    ],
    "deep_cool": [
        {"h": (20, 60), "s": (50, 100), "l": (50, 80)},    # orange/mustard
    ],
    "deep_warm": [
        {"h": (190, 260), "s": (50, 100), "l": (50, 80)},  # cool blue/silver
    ],
    "deep_neutral": [
        {"h": (0, 0), "s": (0, 20), "l": (80, 100)},       # stark white/light gray
    ],
}


def _in_zone(h: float, s: float, l: float, zone: dict) -> bool:
    """Check if HSL values fall within a zone definition."""
    h_min, h_max = zone.get("h", (0, 360))
    s_min, s_max = zone.get("s", (0, 100))
    l_min, l_max = zone.get("l", (0, 100))

    if h_min == 0 and h_max == 0:
        # Special: any hue — only check s and l
        return s_min <= s <= s_max and l_min <= l <= l_max

    in_h = h_min <= h <= h_max
    return in_h and s_min <= s <= s_max and l_min <= l <= l_max


def _affinity(h: float, s: float, l: float, zones: list[dict]) -> float:
    """
    Compute affinity score [0, 1] for a color vs a list of flattering zones.
    1.0 = center of a zone, 0.0 = not in any zone.
    """
    for zone in zones:
        if _in_zone(h, s, l, zone):
            return 1.0
    return 0.0


def color_affinity_for_skin_type(
    hex_color: str,
    skin_type: str,
) -> float:
    """
    Compute [0, 1] affinity score for a hex color vs a skin type.
    Returns negative if in avoid zone (will subtract from final).
    """
    from analysis.color_extractor import hex_to_hsl

    h, s, l = hex_to_hsl(hex_color)

    flattering_zones = _FLATTERING.get(skin_type, [])
    avoid_zones = _AVOID.get(skin_type, [])

    score = _affinity(h, s, l, flattering_zones)

    for zone in avoid_zones:
        if _in_zone(h, s, l, zone):
            score -= 0.5

    return max(-1.0, min(1.0, score))


@dataclass
class SkinTypeColorMatch:
    skin_type: str
    hex_color: str
    color_name: str
    affinity: float
    trend_score: float
    final_match_score: float
    trend_keywords: list[str]


def match_colors_for_skin_type(
    skin_type: str,
    palette_colors: list[dict],
    top_trend_keywords: list[str] | None = None,
    count: int = 6,
) -> list[SkinTypeColorMatch]:
    """
    Select the best colors from the seasonal palette for a given skin type.

    Args:
        skin_type          — one of SKIN_TYPES
        palette_colors     — list of {hex_code, color_name, trend_score, trend_keywords}
        top_trend_keywords — top-10 trend keywords (to ensure relevance constraint)
        count              — how many colors to return (5-6)

    Returns sorted list of SkinTypeColorMatch (best first).
    """
    from analysis.color_extractor import name_hex_color

    matches: list[SkinTypeColorMatch] = []

    for color in palette_colors:
        hex_code = color.get("hex_code", "")
        if not hex_code:
            continue

        trend_score = float(color.get("trend_score", 1.0))
        color_name = color.get("color_name") or name_hex_color(hex_code)
        trend_keywords = color.get("trend_keywords", [])

        affinity = color_affinity_for_skin_type(hex_code, skin_type)
        final_score = affinity * trend_score

        matches.append(SkinTypeColorMatch(
            skin_type=skin_type,
            hex_color=hex_code,
            color_name=color_name,
            affinity=affinity,
            trend_score=trend_score,
            final_match_score=final_score,
            trend_keywords=trend_keywords,
        ))

    matches.sort(key=lambda m: m.final_match_score, reverse=True)

    # Ensure >=3 come from top-10 trends (relevance constraint)
    if top_trend_keywords:
        top_set = set(kw.lower() for kw in top_trend_keywords)
        relevant = [m for m in matches if any(kw.lower() in top_set for kw in m.trend_keywords)]
        others = [m for m in matches if m not in relevant]

        # At least 3 from top trends
        result = relevant[:max(3, count - 2)] + others
        result = result[:count]
    else:
        result = matches[:count]

    return result


def match_all_skin_types(
    palette_colors: list[dict],
    top_trend_keywords: list[str] | None = None,
    count_per_type: int = 6,
) -> dict[str, list[SkinTypeColorMatch]]:
    """
    Run color matching for all 8 skin types.
    Returns {skin_type: [SkinTypeColorMatch, ...]} dict.
    """
    result = {}
    for skin_type in SKIN_TYPES:
        result[skin_type] = match_colors_for_skin_type(
            skin_type, palette_colors, top_trend_keywords, count_per_type
        )
    logger.info("[skin_matcher] Matched colors for all %d skin types", len(SKIN_TYPES))
    return result
