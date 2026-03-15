# Workflow: Fashion Monthly Report

**Type:** Recurring task (runs 1st of every month at 8:00 AM via APScheduler or manual trigger)
**Tool:** `python tools/run_monthly_report.py`

---

## Objective

Generate the full monthly Fashion Report PDF and HTML, then email it to all active subscribers with personalized skin-type color sections.

---

## Inputs

- `trends` and `trend_scores` tables populated by `run_weekly_analysis.py`
- `images` table populated by daily scrape + image pipeline
- `subscribers` table with active subscribers
- `.env` with `GMAIL_APP_PASSWORD`, `GMAIL_FROM_ADDRESS`, `GROQ_API_KEY` or `ANTHROPIC_API_KEY`
- `brand_assets/Logo.png`

---

## Steps

1. **Load trends** — top scored trends from `trend_scores` for current date
2. **Build color palette** — `analysis/color_palette.py` clusters image colors into 8-10 seasonal hex codes
3. **Skin type matching** — `analysis/skin_type_matcher.py` maps palette colors to 8 skin types
4. **AI copy** — `ai_writer/writer.py` generates descriptions, color pairings, styling tips, predictions, fading notes
5. **Create report DB row** — inserts row in `reports` table with issue number and paths
6. **Render HTML** — `report/html_report.py` assembles all Jinja2 templates into single HTML (base64 images)
7. **Generate PDF** — `report/pdf_generator.py` calls WeasyPrint to convert HTML → A4 PDF
8. **Trend cards** — `report/trend_card_generator.py` generates 1080×1080 JPEG per trend
9. **Email delivery** — `email_system/email_sender.py` sends personalized HTML email + PDF attachment to each subscriber at 1 email/2s

---

## Outputs

- **PDF:** `.tmp/reports/YYYY-MM/fashion-report-issue-N.pdf`
- **HTML:** `.tmp/reports/YYYY-MM/fashion-report-issue-N.html`
- **Trend cards:** `.tmp/trend_cards/<slug>.jpg`
- **DB:** `reports` table row; `email_log` rows per subscriber
- **Delivered:** personalized email to each active subscriber

---

## Edge Cases & Error Handling

| Situation | Behavior |
|-----------|----------|
| No scored trends | Exits 2 (critical — run weekly analysis first) |
| AI not configured | Skips AI copy, uses template placeholder text |
| WeasyPrint not installed | Skips PDF, saves HTML only |
| Gmail not configured | Skips email, logs info |
| Email to one subscriber fails | Logs error, continues with next subscriber |
| Subscriber has no skin type set | Shows all skin types in full |

---

## Quick Reference

```bash
# Full report build + email
python tools/run_monthly_report.py

# Build HTML only (no PDF, no email) — for testing templates
python tools/run_monthly_report.py --dry-run

# Skip AI copy (faster, good for first test)
python tools/run_monthly_report.py --no-ai

# Override issue number
python tools/run_monthly_report.py --issue 3
```
