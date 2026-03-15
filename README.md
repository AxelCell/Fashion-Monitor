# Fashion Report

A fully automated monthly fashion trend monitoring and report generation system.
Scrapes 13 sources daily, scores trends with NLP + weighted formula, and generates
a Pinterest-style visual PDF report emailed to subscribers with personalized skin-tone color guides.

---

## Quick Start

```bash
# 1. Install dependencies
pip install -r requirements.txt
python -m spacy download en_core_web_sm

# 2. Copy and fill in your API keys
cp .env.example .env
# Edit .env — only GROQ_API_KEY is required to start

# 3. Run the daily scrape
python tools/run_daily_scrape.py

# 4. Run weekly analysis
python tools/run_weekly_analysis.py

# 5. Generate a report (dry-run = HTML only, no email)
python tools/run_monthly_report.py --dry-run

# 6. Add yourself as subscriber
python tools/add_subscriber.py your@email.com --name "You" --skin-type fair_cool

# 7. Start the scheduler (runs everything automatically)
python scheduler/main_scheduler.py
```

---

## Pipeline Overview

```
Daily (2 AM)     → run_daily_scrape.py    → raw_data_points DB table + JSON dumps
Weekly (Monday)  → run_weekly_analysis.py → trends + trend_scores DB tables + Google Sheets
Monthly (1st)    → run_monthly_report.py  → PDF + HTML + trend cards + subscriber emails
```

---

## What Gets Scraped

| Source | Authority | Notes |
|--------|-----------|-------|
| Google Trends | — | Always active, no key needed |
| Vogue | 0.90 | Web scraping |
| Elle | 0.85 | Web scraping |
| WWD | 0.85 | Web scraping |
| GQ | 0.80 | Web scraping |
| Highsnobiety | 0.75 | Web scraping |
| Hypebeast | 0.70 | Web scraping |
| Net-a-Porter | 0.65 | Web scraping |
| ASOS | 0.60 | Web scraping |
| Zara | 0.60 | Web scraping |
| H&M | 0.55 | Web scraping |
| YouTube | variable | Requires `YOUTUBE_API_KEY` |
| Shein | 0.30 | Web scraping |
| Pinterest | — | Stub (pending API approval) |
| Reddit | — | Stub (pending API registration) |

---

## Trend Scoring Formula

```
score = (frequency×0.25 + engagement×0.30 + velocity×0.30 + authority×0.15) × 100
```

- **frequency** — mention count, normalized across all trends
- **engagement** — views/likes/saves, normalized per source
- **velocity** — (today − 7d avg) / 7d avg, capped ±1.0
- **authority** — weighted avg source authority for all sources citing this trend
- +5 novelty bonus for trends < 3 days old

Lifecycle stages: **Emerging** (score<35, velocity>0.2) → **Rising** (35-65) → **Peak** (>65) → **Declining** (velocity<-0.1)

---

## Image Selection (5-Component Scoring)

Each image scored 0–100 across 5 components (20 pts each):

1. **Resolution** — ≥800px=20, 600-800=15, 400-600=10, <400=reject
2. **Composition** — portrait 2:3 ratio=20, square=15, landscape=10, flat-lay=reject
3. **Authority** — from source authority table (Vogue image=20, YouTube thumbnail=5)
4. **Aesthetic** — brightness + Laplacian sharpness + background cleanliness
5. **Diversity bonus** — mix of settings, skin tones, source domains, orientations

Full score log in `image_selection_log` DB table.

---

## Environment Variables

| Variable | Required | Notes |
|----------|----------|-------|
| `GROQ_API_KEY` | Yes (for AI) | Free tier at console.groq.com |
| `ANTHROPIC_API_KEY` | No | Auto-fallback from Groq |
| `YOUTUBE_API_KEY` | No | Enables YouTube scraper |
| `GOOGLE_SHEET_ID` | No | Enables Google Sheets export |
| `GMAIL_APP_PASSWORD` | No | Enables email delivery |
| `GMAIL_FROM_ADDRESS` | No | Gmail sender address |
| `PINTEREST_API_KEY` | No | Stub until API approved |
| `REDDIT_CLIENT_ID/SECRET` | No | Stub until API registered |

---

## Running Tests

```bash
pip install pytest
pytest tests/ -v
```

---

## Cloud Migration

The system is designed to move from local Windows to cloud without code changes:

1. **Database**: Change one line in `config/settings.py`: `DB_PATH` → PostgreSQL URL
2. **Paths**: All paths use `pathlib.Path` — no Windows-specific code
3. **Scheduler**: Replace `scheduler/main_scheduler.py` with cron jobs or cloud scheduler
4. **Email**: SMTP_SSL works the same on any server
5. **Subscribers**: `subscriber_manager.py` methods are FastAPI-handler-ready

### Windows Service (NSSM)

```bash
nssm install FashionReportScheduler python scheduler/main_scheduler.py
nssm set FashionReportScheduler AppDirectory "d:\Software\Work\Project"
nssm start FashionReportScheduler
```

### Linux systemd

```ini
[Unit]
Description=Fashion Report Scheduler
After=network.target

[Service]
WorkingDirectory=/path/to/project
ExecStart=/usr/bin/python3 scheduler/main_scheduler.py
Restart=always

[Install]
WantedBy=multi-user.target
```

---

## Project Structure

```
config/          — settings, AI provider, source weights
database/        — SQLAlchemy models, schema, session management
scrapers/        — 13 scrapers + base class
image_pipeline/  — fetch, validate, process, cache, select images
analysis/        — NLP, scoring, lifecycle, gender, color extraction
ai_writer/       — prompt templates + Groq/Anthropic writer
report/          — Jinja2 templates, CSS, PDF generator, trend cards
email_system/    — subscriber management, email sending, templates
alerts/          — score monitoring, alert engine
scheduler/       — APScheduler orchestration
tools/           — WAT CLI tools (run_daily_scrape, run_weekly_analysis, etc.)
workflows/       — markdown SOPs per task
tests/           — pytest test suite
brand_assets/    — Logo.png, fonts
.tmp/            — generated files (gitignored)
```
