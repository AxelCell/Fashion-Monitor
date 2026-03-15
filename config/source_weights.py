"""
Source authority weights used in trend scoring and image selection.
Higher = more trusted. Range: 0.0 – 1.0
Adjust these values without touching any other code.
"""

# ── Trend scoring authority weights ──────────────────────────────────────────
# Used in analysis/trend_scorer.py to weight each source's contribution.

TREND_AUTHORITY: dict[str, float] = {
    "vogue": 0.90,
    "elle": 0.85,
    "wwd": 0.85,
    "gq": 0.80,
    "highsnobiety": 0.75,
    "hypebeast": 0.70,
    "youtube": 0.55,
    "google_trends": 0.60,
    "net_a_porter": 0.65,
    "asos": 0.50,
    "zara": 0.40,
    "hm": 0.40,
    "shein": 0.30,
    "pinterest": 0.70,   # when available
    "reddit": 0.45,       # when available
    "unknown": 0.20,
}

# ── Image source authority scores (0–20, used in image_selector.py) ──────────
# Mapped by source domain keyword to an authority score out of 20.

IMAGE_AUTHORITY: dict[str, int] = {
    "vogue": 20,
    "elle": 20,
    "wwd": 20,
    "net-a-porter": 20,
    "netaporter": 20,
    "gq": 15,
    "highsnobiety": 15,
    "hypebeast": 15,
    "asos": 15,
    "zara": 15,
    "pinterest": 18,        # when available
    "hm": 12,
    "shein": 8,
    "youtube": 5,
    "unknown": 6,
}


def get_trend_weight(source_name: str) -> float:
    """Return trend authority weight for a source name (lowercase slug)."""
    return TREND_AUTHORITY.get(source_name.lower(), TREND_AUTHORITY["unknown"])


def get_image_authority(source_domain: str) -> int:
    """Return image authority score (0-20) for a source domain string."""
    domain = source_domain.lower()
    for key, score in IMAGE_AUTHORITY.items():
        if key in domain:
            return score
    return IMAGE_AUTHORITY["unknown"]
