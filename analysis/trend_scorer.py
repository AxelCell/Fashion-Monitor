"""
Trend Scorer
============
Computes a 0-100 trend score for each keyword using:

    score = (frequency × 0.25 + engagement × 0.30 + velocity × 0.30
             + authority × 0.15) × 100

Sub-scores are all normalized to [0, 1] before weighting.

New trends < 3 days old receive a +5 novelty bonus to surface emerging items.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date, timedelta

logger = logging.getLogger(__name__)

# Scoring weights (must sum to 1.0)
W_FREQUENCY = 0.25
W_ENGAGEMENT = 0.30
W_VELOCITY = 0.30
W_AUTHORITY = 0.15

NOVELTY_BONUS = 5.0   # added for trends < 3 days old
NOVELTY_DAYS = 3


@dataclass
class ScoreComponents:
    """Breakdown of a trend's score components."""
    keyword: str
    frequency_raw: float = 0.0       # raw mention count
    engagement_raw: float = 0.0      # raw engagement sum
    velocity_raw: float = 0.0        # raw velocity (-1 to +1)
    authority_raw: float = 0.0       # weighted avg source authority (0-1)

    frequency_norm: float = 0.0      # normalized to [0,1]
    engagement_norm: float = 0.0
    velocity_norm: float = 0.0
    authority_norm: float = 0.0

    raw_score: float = 0.0           # before novelty bonus, 0-100
    novelty_bonus: float = 0.0
    final_score: float = 0.0         # capped 0-100

    sub_scores: dict = field(default_factory=dict)  # for DB storage


def _safe_norm(value: float, max_val: float) -> float:
    """Normalize value to [0,1] safely."""
    if max_val <= 0:
        return 0.0
    return min(1.0, max(0.0, value / max_val))


def _velocity_to_norm(velocity: float) -> float:
    """
    Convert velocity (day-over-day delta ratio) to [0,1].
    velocity = (today - 7d_avg) / 7d_avg, capped at [-1, 1].
    Map: -1 → 0.0, 0 → 0.5, +1 → 1.0
    """
    capped = max(-1.0, min(1.0, velocity))
    return (capped + 1.0) / 2.0


def score_trends(
    keyword_stats: list[dict],
    first_seen_dates: dict[str, date] | None = None,
    today: date | None = None,
) -> list[ScoreComponents]:
    """
    Score a list of keyword stat dicts.

    Each dict must contain:
        keyword        (str)
        frequency      (int/float) — mention count across all sources
        engagement     (float)     — sum of engagement values
        velocity       (float)     — day-over-day change ratio
        authority      (float)     — weighted avg source authority [0,1]

    `first_seen_dates` — optional {keyword: date} for novelty bonus.
    Returns list of ScoreComponents sorted by final_score descending.
    """
    if not keyword_stats:
        return []

    today = today or date.today()

    # Find max raw values for normalization across all keywords
    max_freq = max((s.get("frequency", 0) for s in keyword_stats), default=1) or 1
    max_eng = max((s.get("engagement", 0) for s in keyword_stats), default=1) or 1

    results: list[ScoreComponents] = []

    for stat in keyword_stats:
        kw = stat.get("keyword", "").strip()
        if not kw:
            continue

        freq_raw = float(stat.get("frequency", 0))
        eng_raw = float(stat.get("engagement", 0))
        vel_raw = float(stat.get("velocity", 0.0))
        auth_raw = max(0.0, min(1.0, float(stat.get("authority", 0.5))))

        freq_norm = _safe_norm(freq_raw, max_freq)
        eng_norm = _safe_norm(eng_raw, max_eng)
        vel_norm = _velocity_to_norm(vel_raw)
        auth_norm = max(0.0, min(1.0, auth_raw))  # already 0-1

        raw_score = (
            freq_norm * W_FREQUENCY
            + eng_norm * W_ENGAGEMENT
            + vel_norm * W_VELOCITY
            + auth_norm * W_AUTHORITY
        ) * 100.0

        # Novelty bonus for new trends
        novelty = 0.0
        if first_seen_dates and kw in first_seen_dates:
            age_days = (today - first_seen_dates[kw]).days
            if age_days < NOVELTY_DAYS:
                novelty = NOVELTY_BONUS

        final = min(100.0, raw_score + novelty)

        comp = ScoreComponents(
            keyword=kw,
            frequency_raw=freq_raw,
            engagement_raw=eng_raw,
            velocity_raw=vel_raw,
            authority_raw=auth_raw,
            frequency_norm=round(freq_norm, 4),
            engagement_norm=round(eng_norm, 4),
            velocity_norm=round(vel_norm, 4),
            authority_norm=round(auth_norm, 4),
            raw_score=round(raw_score, 2),
            novelty_bonus=novelty,
            final_score=round(final, 2),
            sub_scores={
                "frequency": round(freq_norm * W_FREQUENCY * 100, 2),
                "engagement": round(eng_norm * W_ENGAGEMENT * 100, 2),
                "velocity": round(vel_norm * W_VELOCITY * 100, 2),
                "authority": round(auth_norm * W_AUTHORITY * 100, 2),
            },
        )
        results.append(comp)

    results.sort(key=lambda c: c.final_score, reverse=True)
    logger.info("Scored %d trends. Top: %s (%.1f)", len(results),
                results[0].keyword if results else "—",
                results[0].final_score if results else 0)
    return results


def aggregate_raw_data_points(raw_points: list[dict]) -> list[dict]:
    """
    Aggregate raw_data_points rows into keyword stats for scoring.

    Each raw_point dict: {raw_keyword, engagement_value, source_authority,
                          source_name, scraped_at}

    Returns list of {keyword, frequency, engagement, authority} dicts.
    Velocity is set to 0 here — computed separately by velocity_calculator.
    """
    from collections import defaultdict

    keyword_data: dict[str, dict] = defaultdict(lambda: {
        "frequency": 0,
        "engagement": 0.0,
        "authority_sum": 0.0,
        "authority_count": 0,
    })

    for point in raw_points:
        kw = (point.get("raw_keyword") or "").strip().lower()
        if not kw:
            continue
        d = keyword_data[kw]
        d["frequency"] += 1
        d["engagement"] += float(point.get("engagement_value", 0))
        d["authority_sum"] += float(point.get("source_authority", 0.5))
        d["authority_count"] += 1

    stats = []
    for kw, d in keyword_data.items():
        avg_auth = (
            d["authority_sum"] / d["authority_count"]
            if d["authority_count"] > 0 else 0.5
        )
        stats.append({
            "keyword": kw,
            "frequency": d["frequency"],
            "engagement": d["engagement"],
            "velocity": 0.0,  # filled by velocity_calculator
            "authority": avg_auth,
        })

    return stats
