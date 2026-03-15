# Workflow: Fashion Daily Scrape

**Type:** Recurring task (runs daily at 2:00 AM via APScheduler or manual trigger)
**Tool:** `python tools/run_daily_scrape.py`

---

## Objective

Collect raw fashion trend signals from all available data sources and store them in the database for later analysis.

---

## Inputs

- `.env` with configured API keys (YOUTUBE_API_KEY optional)
- `credentials.json` for Google Sheets (optional)
- Live internet access to fashion sites

---

## Steps

1. **Load config** — `config/settings.py` detects which APIs are available and sets `FeatureFlags`
2. **Initialize database** — `database/db.py init_db()` creates tables if they don't exist (idempotent)
3. **Run scrapers in sequence:**
   - `GoogleTrendsScraper` — always runs (pytrends, no key needed)
   - `VogueScraper` — always runs (web scraping, no key needed)
   - `YouTubeScraper` — runs only if `YOUTUBE_API_KEY` is set
   - `PinterestScraper` — stub, returns empty (pending API approval)
   - `RedditScraper` — stub, returns empty (pending API registration)
   - *(Phase 2 scrapers: Elle, GQ, Hypebeast, Highsnobiety, WWD, Zara, H&M, ASOS, Net-a-Porter, Shein)*
4. **Save raw JSON** — each scraper's output is written to `.tmp/raw_scrapes/YYYY-MM-DD/<source>.json`
5. **Write to database** — all items are batch-inserted into `raw_data_points` table (trend_id left NULL — linked during analysis)
6. **Check success threshold** — exits 0 if ≥3 sources returned data, exits 1 if <3

---

## Outputs

- **Database:** new rows in `raw_data_points` table
- **Files:** `.tmp/raw_scrapes/YYYY-MM-DD/*.json` (one per scraper)
- **Log:** `scrape_errors.log` (only if failures occur)

---

## Edge Cases & Error Handling

| Situation | Behavior |
|-----------|----------|
| Single scraper crashes | Logs error, continues with next scraper |
| Site returns 403/429 | Retries with longer delay (up to 3× backoff), then logs and skips |
| YouTube quota exhausted | Logs warning, stops YouTube queries for the day |
| 0 items from a source | Warning logged, not counted as a failure |
| <3 successful sources | Exits with code 1 (alert, but not a crash) |
| Database write fails | Exits with code 2 (critical) |

---

## Learning Log

*(Add notes here when errors occur and how they were fixed)*

---

## Quick Reference

```bash
# Normal daily run
python tools/run_daily_scrape.py

# Test without writing to DB
python tools/run_daily_scrape.py --dry-run

# Check what was collected today
ls .tmp/raw_scrapes/$(date +%Y-%m-%d)/
```
