"""
Lifecycle Classifier
====================
Labels each trend with its lifecycle stage based on score + velocity.

Stages:
  Emerging  — score < 35, velocity > 0.2  (new, accelerating fast)
  Rising    — score 35-65                 (gaining traction)
  Peak      — score > 65                  (at maximum visibility)
  Declining — velocity < -0.1             (losing momentum, any score)
  Stable    — otherwise                   (consistent, not declining)
"""
from __future__ import annotations

import logging
from enum import Enum

logger = logging.getLogger(__name__)


class LifecycleStage(str, Enum):
    EMERGING = "Emerging"
    RISING = "Rising"
    PEAK = "Peak"
    DECLINING = "Declining"
    STABLE = "Stable"


# Thresholds
_PEAK_SCORE = 65.0
_RISING_SCORE_MIN = 35.0
_EMERGING_SCORE_MAX = 35.0
_EMERGING_VELOCITY_MIN = 0.2
_DECLINING_VELOCITY_MAX = -0.1


def classify(score: float, velocity: float) -> LifecycleStage:
    """
    Classify a trend's lifecycle stage.

    Args:
        score    — final trend score (0-100)
        velocity — 7-day velocity (-1 to +1)

    Returns LifecycleStage enum value.
    """
    # Declining takes priority — a high-score trend can still be declining
    if velocity <= _DECLINING_VELOCITY_MAX:
        return LifecycleStage.DECLINING

    if score >= _PEAK_SCORE:
        return LifecycleStage.PEAK

    if _RISING_SCORE_MIN <= score < _PEAK_SCORE:
        return LifecycleStage.RISING

    if score < _EMERGING_SCORE_MAX and velocity > _EMERGING_VELOCITY_MIN:
        return LifecycleStage.EMERGING

    return LifecycleStage.STABLE


def classify_many(
    trend_scores: list[dict],
) -> dict[str, LifecycleStage]:
    """
    Classify multiple trends.

    Each dict: {keyword, score (or final_score), velocity}
    Returns {keyword: LifecycleStage}.
    """
    result = {}
    for t in trend_scores:
        kw = t.get("keyword", "")
        score = float(t.get("final_score") or t.get("score", 0))
        velocity = float(t.get("velocity", 0.0))
        result[kw] = classify(score, velocity)
    return result


def get_report_priority(stage: LifecycleStage) -> int:
    """
    Return sort priority for report ordering.
    Lower number = shown first in report.
    """
    priority = {
        LifecycleStage.PEAK: 1,
        LifecycleStage.RISING: 2,
        LifecycleStage.EMERGING: 3,
        LifecycleStage.STABLE: 4,
        LifecycleStage.DECLINING: 5,
    }
    return priority.get(stage, 9)


def is_reportable(stage: LifecycleStage) -> bool:
    """Return True if this trend should appear in the main trend sections."""
    return stage in (
        LifecycleStage.PEAK,
        LifecycleStage.RISING,
        LifecycleStage.EMERGING,
    )


def is_fading(stage: LifecycleStage) -> bool:
    """Return True if trend belongs in the 'What's Fading' section."""
    return stage == LifecycleStage.DECLINING
