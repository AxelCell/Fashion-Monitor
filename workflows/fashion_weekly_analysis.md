# Workflow: Fashion Weekly Analysis

**Type:** Recurring task (runs every Monday at 6:00 AM via APScheduler or manual trigger)
**Tool:** `python tools/run_weekly_analysis.py`

---

## Objective

Analyse all raw fashion data scraped in the past 7 days. Extract keywords using NLP, score each trend, classify lifecycle stage and gender segment, and write results to the database and Google Sheets.

---

## Inputs

- `raw_data_points` table populated by `run_daily_scrape.py` (last 7 days)
- `.env` with `GOOGLE_SHEET_ID` (optional — Sheets export skipped if missing)
- `credentials.json` / `token.json` for Google OAuth (optional)

---

## Steps

1. **Load config** — `config/settings.py` detects which APIs are available
2. **Initialize database** — `database/db.py init_db()` (idempotent)
3. **Load raw data** — query `raw_data_points` for last 7 days
4. **NLP extraction** — `analysis/nlp_extractor.py` expands context_text into additional keyword instances using spaCy + 200-term seed list
5. **Aggregate** — `analysis/trend_scorer.py aggregate_raw_data_points()` merges keyword instances → per-keyword stats (frequency, engagement, authority)
6. **Velocity** — `analysis/velocity_calculator.py` computes 7-day velocity for existing trends from DB history
7. **Score** — `analysis/trend_scorer.py score_trends()` applies weighted formula:
   `score = (freq×0.25 + engagement×0.30 + velocity×0.30 + authority×0.15) × 100`
8. **Classify lifecycle** — `analysis/lifecycle_classifier.py` → Emerging / Rising / Peak / Declining
9. **Classify gender** — `analysis/gender_classifier.py` → Womenswear / Menswear / Unisex
10. **Categorize** — `analysis/trend_categorizer.py` → Colors / Fabrics / Silhouettes / Patterns / Aesthetics / Brands / Accessories
11. **Write to DB** — upsert `trends` table, insert today's `trend_scores` row
12. **Export to Sheets** — `sheets/sheets_writer.py` updates 'Current Trends' tab, appends 'Historical'
13. **Check success threshold** — exits 0 if ≥5 trends scored, exits 1 if <5

---

## Outputs

- **Database:** updated `trends` table, new rows in `trend_scores`
- **Google Sheets:** 'Current Trends' tab overwritten, 'Historical' tab appended
- **Log:** stdout with top 10 trends, scores, and lifecycle stages

---

## Edge Cases & Error Handling

| Situation | Behavior |
|-----------|----------|
| No raw data for the week | Logs warning, exits 1 (run scrape first) |
| spaCy model not installed | Falls back to seed-word-only extraction |
| Trend exists in DB already | Upserts cleanly — no duplicate trend rows |
| Today's score already exists | Skips insert (idempotent re-runs) |
| Google Sheets not configured | Logs info and skips — not a failure |
| Sheets API quota exceeded | Logs warning, exits 0 (DB write still succeeded) |
| <5 trends scored | Exits 1 (alert) but does not crash |
| DB write fails | Exits 2 (critical) |

---

## Learning Log

*(Add notes here when errors occur and how they were fixed)*

---

## Quick Reference

```bash
# Normal weekly run
python tools/run_weekly_analysis.py

# Test without writing to DB or Sheets
python tools/run_weekly_analysis.py --dry-run

# Look back 14 days instead of 7
python tools/run_weekly_analysis.py --days 14

# Check what trends are in the DB
python -c "
import sys; sys.path.insert(0, '.')
from database.db import get_session
from database.models import Trend, TrendScore
with get_session() as s:
    trends = s.query(Trend).all()
    for t in trends:
        print(t.slug, t.category)
"
```
