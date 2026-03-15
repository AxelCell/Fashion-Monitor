#!/usr/bin/env python3
"""
WAT Tool: Monthly Fashion Report
==================================
Builds the full monthly fashion report:
  1. Loads scored trends from DB
  2. Runs image pipeline (fetch, validate, process, select)
  3. Builds seasonal color palette
  4. Runs skin type color matching
  5. Generates AI copy (descriptions, pairings, styling tips)
  6. Assembles report_context
  7. Renders HTML + PDF
  8. Generates shareable trend cards
  9. Emails to all active subscribers

Exit codes:
  0 — success
  1 — partial failure (PDF generated but email failed, or vice versa)
  2 — critical error (no trends or DB error)

Usage:
  python tools/run_monthly_report.py
  python tools/run_monthly_report.py --dry-run        (generate PDF only, no email)
  python tools/run_monthly_report.py --no-ai          (skip AI copy generation)
  python tools/run_monthly_report.py --issue 2        (override issue number)
"""
from __future__ import annotations

import argparse
import logging
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config.settings import config, features, print_status
from database.db import init_db, get_session

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("run_monthly_report")


def run_report(
    dry_run: bool = False,
    skip_ai: bool = False,
    issue_number: int | None = None,
) -> int:
    print_status()
    logger.info("=" * 55)
    logger.info("  Fashion Report - Monthly Report Build")
    logger.info("  Date: %s", date.today().isoformat())
    logger.info("=" * 55)

    init_db()

    with get_session() as session:
        # ── Step 1: Load trends ───────────────────────────────────────────
        from report.report_builder import _load_top_trends
        trends = _load_top_trends(session)

        if not trends:
            logger.error("No scored trends found. Run run_weekly_analysis.py first.")
            return 2

        logger.info("Loaded %d trends", len(trends))

        # ── Step 2: Color palette ─────────────────────────────────────────
        palette_colors = []
        try:
            from analysis.color_palette import build_palette
            palette_colors = build_palette(trends, session)
            logger.info("Palette: %d colors", len(palette_colors))
        except Exception as exc:
            logger.warning("Color palette failed: %s", exc)

        # ── Step 3: Skin type matching ────────────────────────────────────
        skin_matches = {}
        try:
            from analysis.skin_type_matcher import match_all_skin_types
            top_keywords = [t["keyword"] for t in trends[:10]]
            skin_matches = match_all_skin_types(palette_colors, top_keywords)
        except Exception as exc:
            logger.warning("Skin matching failed: %s", exc)

        # ── Step 4: AI copy ───────────────────────────────────────────────
        ai_copy = {}
        if not skip_ai and features.ai_available:
            try:
                from ai_writer.writer import write_all_for_report
                season = _season_label(date.today())
                ai_copy = write_all_for_report(trends, palette_colors, skin_matches, season)
                logger.info("AI copy generated")
            except Exception as exc:
                logger.warning("AI copy failed: %s", exc)
        else:
            logger.info("AI copy skipped (no AI available or --no-ai flag)")

        # ── Step 5: Create report row in DB ───────────────────────────────
        issue = issue_number or int(config.ISSUE_NUMBER)
        report_id = None
        try:
            from database.models import Report
            month_dir = config.REPORT_OUTPUT_DIR / date.today().strftime("%Y-%m")
            month_dir.mkdir(parents=True, exist_ok=True)
            pdf_path = str(month_dir / f"fashion-report-issue-{issue}.pdf")
            html_path = str(month_dir / f"fashion-report-issue-{issue}.html")

            report_row = Report(
                issue_number=issue,
                report_date=date.today(),
                season_label=_season_label(date.today()),
                pdf_path=pdf_path,
                html_path=html_path,
            )
            session.add(report_row)
            session.flush()
            report_id = report_row.id
        except Exception as exc:
            logger.warning("Could not create report DB row: %s", exc)

        # ── Step 6: Build report context ──────────────────────────────────
        from report.report_builder import build_report_context
        ctx = build_report_context(session, report_id=report_id,
                                   ai_copy=ai_copy, skin_matches=skin_matches)

        # ── Step 7: Render HTML ───────────────────────────────────────────
        from report.html_report import render_full_html
        from report.pdf_generator import save_intermediate_html
        html_str = render_full_html(ctx)
        html_out = save_intermediate_html(html_str, issue)
        logger.info("HTML saved: %s", html_out)

        if dry_run:
            logger.info("DRY RUN - skipping PDF generation and email")
            return 0

        # ── Step 8: Generate PDF ──────────────────────────────────────────
        pdf_path_obj = None
        try:
            from report.pdf_generator import generate_pdf
            pdf_path_obj = generate_pdf(ctx, issue_number=issue)
            if pdf_path_obj:
                logger.info("PDF saved: %s", pdf_path_obj)
            else:
                logger.warning("PDF generation failed")
        except Exception as exc:
            logger.warning("PDF error: %s", exc)

        # ── Step 9: Trend cards ───────────────────────────────────────────
        try:
            from report.trend_card_generator import generate_all_trend_cards
            generate_all_trend_cards(trends, session)
        except Exception as exc:
            logger.warning("Trend cards failed: %s", exc)

        # ── Step 10: Email to subscribers ────────────────────────────────
        email_ok = True
        if features.gmail_enabled:
            try:
                from email_system.email_sender import send_monthly_report
                sent = send_monthly_report(ctx, pdf_path_obj, report_id, session)
                logger.info("Emails sent: %d", sent)
            except Exception as exc:
                logger.warning("Email sending failed: %s", exc)
                email_ok = False
        else:
            logger.info("Email skipped (Gmail not configured or no PDF)")

    exit_code = 0 if email_ok else 1
    logger.info("Monthly report complete. Exit code: %d", exit_code)
    return exit_code


def _season_label(d: date) -> str:
    m = d.month
    if m in (3, 4, 5):   return f"Spring {d.year}"
    if m in (6, 7, 8):   return f"Summer {d.year}"
    if m in (9, 10, 11): return f"Autumn {d.year}"
    return f"Winter {d.year}"


def main() -> None:
    parser = argparse.ArgumentParser(description="Fashion Report - Monthly Report Builder")
    parser.add_argument("--dry-run", action="store_true", help="Build HTML only, no PDF or email")
    parser.add_argument("--no-ai", action="store_true", help="Skip AI copy generation")
    parser.add_argument("--issue", type=int, help="Override issue number")
    args = parser.parse_args()

    exit_code = run_report(
        dry_run=args.dry_run,
        skip_ai=args.no_ai,
        issue_number=args.issue,
    )
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
