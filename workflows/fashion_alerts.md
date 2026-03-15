# Workflow: Fashion Alerts

**Type:** Runs daily after the daily scrape (or manually)
**Tool:** Built into `scheduler/main_scheduler.py` — also callable standalone

---

## Objective

Monitor trend scores daily and send alerts for significant events.

---

## Alert Types

| Alert | Trigger | Action |
|-------|---------|--------|
| **Trend Surge** | Score jumps ≥20 pts overnight | Email admin immediately |
| **New Trend** | Keyword first seen today | Log to DB |
| **Momentum** | Lifecycle: Emerging → Rising | Email admin |
| **Weekly Summary** | Every Friday | Log top 5 trends to DB |

---

## Quick Reference

```bash
# Run manually
python -c "
import sys; sys.path.insert(0, '.')
from database.db import init_db, get_session
from alerts.alert_engine import run_all_checks
init_db()
with get_session() as s:
    alerts = run_all_checks(s)
    print(f'{len(alerts)} alerts triggered')
"

# Add a subscriber
python tools/add_subscriber.py your@email.com --name "Jane" --skin-type fair_cool

# List subscribers
python tools/add_subscriber.py --list

# Unsubscribe
python tools/add_subscriber.py --unsubscribe old@email.com
```
