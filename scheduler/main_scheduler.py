"""
Main Scheduler
==============
APScheduler-based scheduler that runs all pipeline jobs automatically.

Schedule:
  - Daily 2:00 AM    — run_daily_scrape
  - Monday 6:00 AM   — run_weekly_analysis
  - 1st of month 8AM — run_monthly_report
  - Daily post-scrape — run_alerts

Run in foreground:
  python scheduler/main_scheduler.py

Run as background service (Windows NSSM or Linux systemd — see README).
"""
from __future__ import annotations

import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("scheduler")


def job_daily_scrape():
    logger.info("[scheduler] Starting daily scrape job")
    try:
        from tools.run_daily_scrape import run_scrape
        code = run_scrape()
        logger.info("[scheduler] Daily scrape done. Exit code: %d", code)

        # Run alerts after scrape
        job_alerts()
    except Exception as exc:
        logger.error("[scheduler] Daily scrape failed: %s", exc, exc_info=True)


def job_weekly_analysis():
    logger.info("[scheduler] Starting weekly analysis job")
    try:
        from tools.run_weekly_analysis import run_analysis
        code = run_analysis()
        logger.info("[scheduler] Weekly analysis done. Exit code: %d", code)
    except Exception as exc:
        logger.error("[scheduler] Weekly analysis failed: %s", exc, exc_info=True)


def job_monthly_report():
    logger.info("[scheduler] Starting monthly report job")
    try:
        from tools.run_monthly_report import run_report
        code = run_report()
        logger.info("[scheduler] Monthly report done. Exit code: %d", code)
    except Exception as exc:
        logger.error("[scheduler] Monthly report failed: %s", exc, exc_info=True)


def job_alerts():
    logger.info("[scheduler] Running alert checks")
    try:
        from database.db import get_session
        from alerts.alert_engine import run_all_checks
        with get_session() as session:
            alerts = run_all_checks(session)
            logger.info("[scheduler] Alerts: %d triggered", len(alerts))
    except Exception as exc:
        logger.error("[scheduler] Alert check failed: %s", exc, exc_info=True)


def start():
    try:
        from apscheduler.schedulers.blocking import BlockingScheduler
        from apscheduler.triggers.cron import CronTrigger
    except ImportError:
        logger.error("APScheduler not installed. Run: pip install apscheduler")
        sys.exit(1)

    from database.db import init_db
    init_db()

    scheduler = BlockingScheduler(timezone="UTC")

    # Daily scrape: 2:00 AM UTC
    scheduler.add_job(
        job_daily_scrape,
        CronTrigger(hour=2, minute=0),
        id="daily_scrape",
        name="Daily Fashion Scrape",
        misfire_grace_time=3600,
    )

    # Weekly analysis: every Monday 6:00 AM UTC
    scheduler.add_job(
        job_weekly_analysis,
        CronTrigger(day_of_week="mon", hour=6, minute=0),
        id="weekly_analysis",
        name="Weekly Trend Analysis",
        misfire_grace_time=3600,
    )

    # Monthly report: 1st of every month, 8:00 AM UTC
    scheduler.add_job(
        job_monthly_report,
        CronTrigger(day=1, hour=8, minute=0),
        id="monthly_report",
        name="Monthly Report Builder",
        misfire_grace_time=3600,
    )

    logger.info("=" * 55)
    logger.info("  Fashion Report Scheduler Started")
    logger.info("  Daily scrape:    02:00 UTC")
    logger.info("  Weekly analysis: Monday 06:00 UTC")
    logger.info("  Monthly report:  1st of month 08:00 UTC")
    logger.info("  Press Ctrl+C to stop")
    logger.info("=" * 55)

    try:
        scheduler.start()
    except KeyboardInterrupt:
        logger.info("Scheduler stopped by user")


if __name__ == "__main__":
    start()
