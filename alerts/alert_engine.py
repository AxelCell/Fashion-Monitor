"""
Alert Engine
============
Monitors trend scores and fires alerts for significant events:

  - Score jump >= 20 pts since last check          → "Trend Surge" alert
  - New keyword first seen today (age < 1 day)     → "New Trend" alert
  - Lifecycle transition Emerging → Rising          → "Momentum" alert
  - Friday summary of top 5 trends for the week    → "Weekly Summary" alert

Alerts are written to the `alerts` table and optionally emailed to admin.
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, timezone

logger = logging.getLogger(__name__)

SCORE_JUMP_THRESHOLD = 20.0   # pts


def check_score_jumps(session) -> list[dict]:
    """
    Find trends where today's score jumped >= 20 pts vs yesterday.
    Returns list of alert dicts.
    """
    from database.models import Trend, TrendScore

    today = date.today()
    yesterday = today - timedelta(days=1)

    alerts = []
    trends = session.query(Trend).all()

    for trend in trends:
        today_score = (
            session.query(TrendScore)
            .filter_by(trend_id=trend.id, score_date=today)
            .first()
        )
        yesterday_score = (
            session.query(TrendScore)
            .filter_by(trend_id=trend.id, score_date=yesterday)
            .first()
        )

        if today_score and yesterday_score:
            delta = today_score.raw_score - yesterday_score.raw_score
            if delta >= SCORE_JUMP_THRESHOLD:
                alerts.append({
                    "trend_id": trend.id,
                    "trend_name": trend.display_name,
                    "alert_type": "Trend Surge",
                    "alert_message": (
                        f"{trend.display_name} jumped {delta:.1f} points overnight "
                        f"(now {today_score.raw_score:.1f}/100)."
                    ),
                    "delta_value": delta,
                })

    return alerts


def check_new_trends(session) -> list[dict]:
    """Find trends first seen today."""
    from database.models import Trend

    today = date.today()
    new_trends = session.query(Trend).filter_by(first_seen_date=today).all()

    return [
        {
            "trend_id": t.id,
            "trend_name": t.display_name,
            "alert_type": "New Trend",
            "alert_message": f"New trend detected: {t.display_name} ({t.category})",
            "delta_value": None,
        }
        for t in new_trends
    ]


def check_lifecycle_transitions(session) -> list[dict]:
    """Find trends that moved from Emerging to Rising today."""
    from database.models import Trend, TrendScore

    today = date.today()
    yesterday = today - timedelta(days=1)
    alerts = []

    trends = session.query(Trend).all()
    for trend in trends:
        today_s = session.query(TrendScore).filter_by(
            trend_id=trend.id, score_date=today).first()
        yest_s = session.query(TrendScore).filter_by(
            trend_id=trend.id, score_date=yesterday).first()

        if today_s and yest_s:
            if (yest_s.lifecycle_stage == "Emerging"
                    and today_s.lifecycle_stage == "Rising"):
                alerts.append({
                    "trend_id": trend.id,
                    "trend_name": trend.display_name,
                    "alert_type": "Momentum",
                    "alert_message": (
                        f"{trend.display_name} has moved from Emerging to Rising "
                        f"with a score of {today_s.raw_score:.1f}."
                    ),
                    "delta_value": today_s.raw_score - yest_s.raw_score,
                })

    return alerts


def friday_weekly_summary(session) -> list[dict]:
    """Generate weekly top-5 summary (only fires on Fridays)."""
    from database.models import Trend, TrendScore

    if date.today().weekday() != 4:  # 4 = Friday
        return []

    today = date.today()
    rows = (
        session.query(Trend, TrendScore)
        .join(TrendScore, TrendScore.trend_id == Trend.id)
        .filter(TrendScore.score_date == today)
        .order_by(TrendScore.raw_score.desc())
        .limit(5)
        .all()
    )

    if not rows:
        return []

    top_list = "\n".join(
        f"{i+1}. {trend.display_name} ({score.raw_score:.1f})"
        for i, (trend, score) in enumerate(rows)
    )
    return [{
        "trend_id": None,
        "trend_name": "Weekly Summary",
        "alert_type": "Weekly Summary",
        "alert_message": f"This week's top trends:\n{top_list}",
        "delta_value": None,
    }]


def run_all_checks(session, notify_admin: bool = True) -> list[dict]:
    """
    Run all alert checks and save results to DB.
    Optionally emails admin for urgent alerts.
    Returns list of all alerts triggered.
    """
    from database.models import Alert

    all_alerts = []
    all_alerts.extend(check_score_jumps(session))
    all_alerts.extend(check_new_trends(session))
    all_alerts.extend(check_lifecycle_transitions(session))
    all_alerts.extend(friday_weekly_summary(session))

    now = datetime.now(timezone.utc)
    for alert_data in all_alerts:
        alert = Alert(
            trend_id=alert_data.get("trend_id"),
            alert_type=alert_data["alert_type"],
            alert_message=alert_data["alert_message"],
            triggered_at=now,
            delta_value=alert_data.get("delta_value"),
        )
        session.add(alert)
        logger.info("[alerts] %s: %s", alert_data["alert_type"], alert_data["alert_message"])

    if notify_admin and all_alerts:
        _notify_admin(all_alerts)

    logger.info("[alerts] %d alerts triggered", len(all_alerts))
    return all_alerts


def _notify_admin(alerts: list[dict]) -> None:
    """Send alert email to admin (GMAIL_FROM_ADDRESS = admin)."""
    from config.settings import config
    from email_system.email_sender import send_single

    if not config.GMAIL_FROM_ADDRESS:
        return

    try:
        from jinja2 import Template
        from pathlib import Path

        tmpl_path = config.BASE_DIR / "email_system" / "templates" / "alert.html"
        urgent = [a for a in alerts if a["alert_type"] in ("Trend Surge", "Momentum")]
        if not urgent:
            return

        alert = urgent[0]
        tmpl = Template(tmpl_path.read_text(encoding="utf-8")) if tmpl_path.exists() else None
        html = tmpl.render(**alert) if tmpl else f"<p>{alert['alert_message']}</p>"

        send_single(
            to_email=config.GMAIL_FROM_ADDRESS,
            subject=f"Fashion Alert: {alert['alert_type']}",
            html_body=html,
        )
    except Exception as exc:
        logger.warning("[alerts] Admin notify failed: %s", exc)
