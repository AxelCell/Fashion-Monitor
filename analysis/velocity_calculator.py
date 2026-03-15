"""
Velocity Calculator
===================
Computes how fast a trend is rising or falling.

velocity = (today_score - 7d_avg) / 7d_avg
  - Capped to [-1.0, +1.0]
  - Positive = rising, negative = falling

Also computes day-over-day delta for granular tracking.
"""
from __future__ import annotations

import logging
from datetime import date, timedelta

logger = logging.getLogger(__name__)


def compute_velocity(
    today_score: float,
    historical_scores: list[float],
) -> float:
    """
    Compute velocity from today's score and a list of recent daily scores.

    `historical_scores` — ordered list of past scores (oldest first).
    Uses last 7 available scores as the baseline average.

    Returns velocity capped to [-1.0, +1.0]. Returns 0.0 if no history.
    """
    if not historical_scores:
        return 0.0

    window = historical_scores[-7:]  # last 7 days
    avg = sum(window) / len(window)

    if avg == 0:
        # No baseline — new trend
        return 1.0 if today_score > 0 else 0.0

    raw = (today_score - avg) / avg
    return max(-1.0, min(1.0, raw))


def compute_day_over_day(
    today_score: float,
    yesterday_score: float,
) -> float:
    """
    Day-over-day percentage change, capped to [-1.0, +1.0].
    Returns 0.0 if yesterday_score is 0.
    """
    if yesterday_score == 0:
        return 0.0 if today_score == 0 else 1.0
    raw = (today_score - yesterday_score) / yesterday_score
    return max(-1.0, min(1.0, raw))


def compute_velocities_from_db(
    trend_id: int,
    session,
    today: date | None = None,
) -> tuple[float, float]:
    """
    Load score history from DB and compute (velocity_7d, velocity_1d).

    Returns (velocity_7d, velocity_1d).
    """
    from database.models import TrendScore

    today = today or date.today()
    seven_days_ago = today - timedelta(days=7)

    scores = (
        session.query(TrendScore)
        .filter(
            TrendScore.trend_id == trend_id,
            TrendScore.score_date >= seven_days_ago,
            TrendScore.score_date <= today,
        )
        .order_by(TrendScore.score_date.asc())
        .all()
    )

    if not scores:
        return 0.0, 0.0

    score_values = [s.raw_score for s in scores]
    today_score = score_values[-1]

    # 7d velocity
    vel_7d = compute_velocity(today_score, score_values[:-1])

    # Day-over-day
    yesterday_score = score_values[-2] if len(score_values) >= 2 else 0.0
    vel_1d = compute_day_over_day(today_score, yesterday_score)

    return vel_7d, vel_1d


def batch_compute_velocities(
    keyword_history: dict[str, list[float]],
    today_scores: dict[str, float],
) -> dict[str, float]:
    """
    Compute velocity for many keywords at once.

    `keyword_history` — {keyword: [historical_scores oldest→newest]}
    `today_scores`    — {keyword: today_score}

    Returns {keyword: velocity}.
    """
    result = {}
    for kw, today_score in today_scores.items():
        history = keyword_history.get(kw, [])
        result[kw] = compute_velocity(today_score, history)
    return result
