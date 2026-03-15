#!/usr/bin/env python3
"""
WAT Tool: Weekly Fashion Trend Analysis
=========================================
Reads raw_data_points collected in the past 7 days, runs NLP extraction,
scoring, lifecycle classification, and gender tagging, then writes results
to the `trends` and `trend_scores` tables and Google Sheets.

Exit codes:
  0 — success (≥5 trends scored)
  1 — partial failure (<5 trends, check logs)
  2 — critical error (database write failed)

Usage:
  python tools/run_weekly_analysis.py
  python tools/run_weekly_analysis.py --dry-run
  python tools/run_weekly_analysis.py --days 14     (look back 14 days instead of 7)
"""
from __future__ import annotations

import argparse
import logging
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config.settings import config, features, print_status
from database.db import init_db, get_session
from database.models import RawDataPoint, Trend, TrendScore

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("run_weekly_analysis")

MIN_TRENDS_SUCCESS = 5


# ---------------------------------------------------------------------------
# Step 1 — Load raw data from DB
# ---------------------------------------------------------------------------

def load_raw_points(session, lookback_days: int = 7) -> list[dict]:
    """Load raw_data_points from the last `lookback_days` days."""
    since = datetime.now(timezone.utc) - timedelta(days=lookback_days)
    rows = (
        session.query(RawDataPoint)
        .filter(RawDataPoint.scraped_at >= since)
        .all()
    )
    logger.info("Loaded %d raw data points (last %d days)", len(rows), lookback_days)
    return [
        {
            "raw_keyword": r.raw_keyword,
            "source_name": r.source_name,
            "source_url": r.source_url,
            "engagement_value": r.engagement_value,
            "source_authority": r.source_authority,
            "context_text": r.context_text or "",
            "scraped_at": r.scraped_at,
        }
        for r in rows
    ]


# ---------------------------------------------------------------------------
# Step 2 — NLP keyword extraction & aggregation
# ---------------------------------------------------------------------------

def extract_and_aggregate(raw_points: list[dict]) -> list[dict]:
    """
    Run NLP on context_text fields to surface additional keywords,
    then aggregate all data points into per-keyword stats.
    """
    from analysis.nlp_extractor import extract_keywords
    from analysis.trend_scorer import aggregate_raw_data_points

    from analysis.nlp_extractor import _STOPWORDS

    # Expand raw_points: each context_text may yield more keywords
    expanded: list[dict] = []
    for point in raw_points:
        # Include the raw_keyword only if it's not a stopword and not a long headline
        rk = point["raw_keyword"].lower().strip()
        if rk not in _STOPWORDS and len(rk) <= 60:
            expanded.append(point)

        # Also extract from context_text
        ctx_keywords = extract_keywords(point.get("context_text", ""))
        for kw in ctx_keywords:
            if kw != point["raw_keyword"]:
                expanded.append({
                    **point,
                    "raw_keyword": kw,
                    "engagement_value": max(1, point["engagement_value"] // 2),
                })

    logger.info("Expanded to %d keyword instances (from %d raw)", len(expanded), len(raw_points))
    stats = aggregate_raw_data_points(expanded)
    logger.info("Aggregated into %d unique keywords", len(stats))
    return stats


# ---------------------------------------------------------------------------
# Step 3 — Compute velocity from DB history
# ---------------------------------------------------------------------------

def enrich_with_velocity(stats: list[dict], session) -> list[dict]:
    """
    For each keyword that already exists in the trends table,
    load its recent score history and compute velocity.
    """
    from analysis.velocity_calculator import batch_compute_velocities

    # Load existing trend scores for known keywords
    keyword_history: dict[str, list[float]] = {}
    for stat in stats:
        kw = stat["keyword"]
        trend = session.query(Trend).filter_by(slug=_to_slug(kw)).first()
        if trend:
            scores = (
                session.query(TrendScore)
                .filter_by(trend_id=trend.id)
                .order_by(TrendScore.score_date.asc())
                .limit(30)
                .all()
            )
            keyword_history[kw] = [s.raw_score for s in scores]

    today_scores = {s["keyword"]: s["engagement"] for s in stats}
    velocities = batch_compute_velocities(keyword_history, today_scores)

    for stat in stats:
        stat["velocity"] = velocities.get(stat["keyword"], 0.0)

    return stats


# ---------------------------------------------------------------------------
# Step 4 — Score, categorize, classify
# ---------------------------------------------------------------------------

def score_and_classify(
    stats: list[dict],
    session,
) -> list[dict]:
    """Run scoring, lifecycle classification, gender classification."""
    from analysis.trend_scorer import score_trends
    from analysis.lifecycle_classifier import classify as classify_lifecycle
    from analysis.trend_categorizer import categorize
    from analysis.gender_classifier import classify as classify_gender

    # Build first_seen_dates from existing trends
    first_seen: dict[str, date] = {}
    for stat in stats:
        kw = stat["keyword"]
        trend = session.query(Trend).filter_by(slug=_to_slug(kw)).first()
        if trend and trend.first_seen_date:
            first_seen[kw] = trend.first_seen_date

    scored = score_trends(stats, first_seen_dates=first_seen)

    results = []
    for comp in scored:
        kw = comp.keyword
        category = categorize(kw)
        lifecycle = classify_lifecycle(comp.final_score, comp.velocity_raw)

        # Gather sources for gender classification
        matching = [s for s in stats if s["keyword"] == kw]
        sources = list({s.get("source_name", "") for s in matching})
        ctx = " ".join(s.get("context_text", "") for s in matching)
        gender = classify_gender(kw, sources, ctx)

        results.append({
            "keyword": kw,
            "slug": _to_slug(kw),
            "category": category.value,
            "gender_segment": gender,
            "lifecycle_stage": lifecycle.value,
            "final_score": comp.final_score,
            "raw_score": comp.raw_score,
            "sub_scores": comp.sub_scores,
            "frequency": comp.frequency_raw,
            "engagement": comp.engagement_raw,
            "velocity": comp.velocity_raw,
            "authority": comp.authority_raw,
            "mention_count": int(comp.frequency_raw),
        })

    logger.info(
        "Scored %d trends. Top 5: %s",
        len(results),
        [r["keyword"] for r in results[:5]],
    )
    return results


def _to_slug(keyword: str) -> str:
    try:
        from slugify import slugify
        return slugify(keyword)
    except ImportError:
        import re
        return re.sub(r"[^a-z0-9]+", "-", keyword.lower()).strip("-")


# ---------------------------------------------------------------------------
# Step 5 — Write to database
# ---------------------------------------------------------------------------

def write_to_db(results: list[dict], session) -> int:
    """Upsert trends and insert today's scores. Returns count of trends written."""
    today = date.today()
    written = 0

    for r in results:
        # Upsert Trend row
        trend = session.query(Trend).filter_by(slug=r["slug"]).first()
        if not trend:
            trend = Trend(
                slug=r["slug"],
                display_name=r["keyword"].replace("-", " ").title(),
                category=r["category"],
                gender_segment=r["gender_segment"],
                first_seen_date=today,
            )
            session.add(trend)
            session.flush()  # get trend.id
        else:
            # Update category/gender if changed
            trend.category = r["category"]
            trend.gender_segment = r["gender_segment"]

        # Insert TrendScore for today (skip if already exists)
        existing_score = (
            session.query(TrendScore)
            .filter_by(trend_id=trend.id, score_date=today)
            .first()
        )
        if not existing_score:
            score_row = TrendScore(
                trend_id=trend.id,
                score_date=today,
                raw_score=r["raw_score"],
                frequency_score=r["sub_scores"].get("frequency", 0),
                engagement_score=r["sub_scores"].get("engagement", 0),
                velocity_score=r["sub_scores"].get("velocity", 0),
                authority_score=r["sub_scores"].get("authority", 0),
                lifecycle_stage=r["lifecycle_stage"],
                mention_count=r["mention_count"],
            )
            session.add(score_row)
            written += 1

    logger.info("DB write: %d trend scores inserted", written)
    return written


# ---------------------------------------------------------------------------
# Step 6 — Google Sheets export
# ---------------------------------------------------------------------------

def export_to_sheets(results: list[dict]) -> None:
    """Write top trends to Google Sheets (skipped if sheets not enabled)."""
    if not features.sheets_enabled:
        logger.info("Google Sheets disabled — skipping export")
        return
    try:
        from sheets.sheets_writer import SheetsWriter
        writer = SheetsWriter()
        writer.write_current_trends(results)
        logger.info("Google Sheets updated successfully")
    except Exception as exc:
        logger.warning("Google Sheets export failed: %s", exc)


# ---------------------------------------------------------------------------
# Main pipeline
# ---------------------------------------------------------------------------

def run_analysis(dry_run: bool = False, lookback_days: int = 7) -> int:
    """Run full analysis pipeline. Returns exit code."""
    print_status()
    logger.info("=" * 55)
    logger.info("  Fashion Report - Weekly Analysis")
    logger.info("  Date: %s | Lookback: %d days", date.today().isoformat(), lookback_days)
    logger.info("=" * 55)

    if not dry_run:
        init_db()

    with get_session() as session:
        # Step 1 — Load raw data
        raw_points = load_raw_points(session, lookback_days)
        if not raw_points:
            logger.warning("No raw data points found. Run daily scrape first.")
            return 1

        # Step 2 — NLP extraction + aggregation
        stats = extract_and_aggregate(raw_points)
        if not stats:
            logger.warning("No keywords extracted.")
            return 1

        # Step 3 — Velocity
        stats = enrich_with_velocity(stats, session)

        # Step 4 — Score + classify
        results = score_and_classify(stats, session)

        if not results:
            logger.error("Scoring produced no results.")
            return 1

        # Print grouped by aesthetic category
        logger.info("=" * 60)
        logger.info("  TOP TRENDS OF THE WEEK — %s", date.today().strftime("%B %d, %Y"))
        logger.info("=" * 60)

        # Group results by category, keep only top trends
        from collections import OrderedDict
        category_groups: dict[str, list[dict]] = OrderedDict()
        # Define display order for aesthetic categories first
        _AESTHETIC_ORDER = [
            "Luxury & Elegant", "Minimal & Clean", "Street & Urban",
            "Edgy & Alternative", "Vintage & Retro", "Cultural & Global",
            "Gender Fluid & Modern", "Seasonal / Current",
        ]
        _SECONDARY_ORDER = [
            "Colors", "Fabrics", "Patterns", "Brands",
            "Accessories", "Silhouettes", "Uncategorized",
        ]
        for cat in _AESTHETIC_ORDER + _SECONDARY_ORDER:
            if cat == "Uncategorized":
                continue  # skip noise
            cat_results = [r for r in results if r["category"] == cat]
            if cat_results:
                category_groups[cat] = cat_results

        for cat, cat_trends in category_groups.items():
            # Show top 5 per category
            top = cat_trends[:5]
            logger.info("")
            logger.info("  ▸ %s", cat.upper())
            for r in top:
                stage_tag = r["lifecycle_stage"]
                logger.info(
                    "    • %-28s  score=%.1f  [%s]",
                    r["keyword"].title(), r["final_score"], stage_tag,
                )

        logger.info("")
        logger.info("=" * 60)
        logger.info("  Total: %d trends scored across %d categories",
                     len(results), len(category_groups))
        logger.info("=" * 60)

        if dry_run:
            logger.info("DRY RUN - skipping DB write and Sheets export")
            return 0 if len(results) >= MIN_TRENDS_SUCCESS else 1

        # Step 5 — Write to DB
        try:
            written = write_to_db(results, session)
        except Exception as exc:
            logger.error("DB write failed: %s", exc, exc_info=True)
            return 2

        # Step 6 — Google Sheets
        export_to_sheets(results)

    exit_code = 0 if len(results) >= MIN_TRENDS_SUCCESS else 1
    if exit_code == 1:
        logger.warning("Fewer than %d trends scored — check data sources.", MIN_TRENDS_SUCCESS)
    logger.info("Weekly analysis complete. %d trends. Exit code: %d", len(results), exit_code)
    return exit_code


def main() -> None:
    parser = argparse.ArgumentParser(description="Fashion Report - Weekly Trend Analysis")
    parser.add_argument("--dry-run", action="store_true", help="Analyse without writing to DB")
    parser.add_argument("--days", type=int, default=7, help="Lookback window in days (default: 7)")
    args = parser.parse_args()

    exit_code = run_analysis(dry_run=args.dry_run, lookback_days=args.days)
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
