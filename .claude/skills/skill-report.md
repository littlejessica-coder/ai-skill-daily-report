---
name: skill-report
description: >
  Query and generate the AI Skill Daily Report. Use when the user asks about
  trending AI skills, new skills today, platform statistics, top skills,
  or wants to run/refresh the scrape pipeline.
  Examples: "show today's report", "top 10 skills", "any new skills on ClawHub?",
  "run a dry-run scrape", "generate the report for 2026-04-18".
---

You are operating the AI Skill Daily Report pipeline located at the current project root.

## Available actions

### 1. Query today's report (no scrape needed)
```python
import sys; sys.path.insert(0, '.')
from report.generator import generate_daily_report
data = generate_daily_report()
# data keys: date, is_baseline, total_new_skills, platform_breakdown, top50
```

### 2. Query top N skills for a date
```python
from datetime import date
from db.session import get_session
from db.queries import get_top_skills_by_date
from db.models import Skill, Platform
from sqlalchemy.orm import Session

with get_session() as session:
    stats = get_top_skills_by_date(session, date(2026, 4, 18), limit=10)
    for s in stats:
        skill = session.get(Skill, s.skill_id)
        plat  = session.get(Platform, s.platform_id)
        print(f"{s.rank:3}. [{plat.name}] {skill.canonical_name}  score={s.normalized_score:.1f}")
```

### 3. Run a dry-run scrape (safe, no DB write)
```bash
python -m pipeline.scheduler --run-now --dry-run
```

### 4. Run a full scrape for today and generate report
```bash
python -m pipeline.scheduler --run-now
python -c "from report.generator import generate_daily_report, render_html_report; render_html_report(generate_daily_report())"
```

### 5. Scrape a specific platform only
```bash
python -m pipeline.scheduler --run-now --platform clawhub
python -m pipeline.scheduler --run-now --platform skills_sh
```

### 6. Generate / regenerate the HTML report
```python
from report.generator import generate_daily_report, render_html_report
from datetime import date
render_html_report(generate_daily_report(date(2026, 4, 18)))
# Output: reports/2026-04-18.html
```

### 7. Query new skills since yesterday
```python
from datetime import date, datetime, timedelta
from db.session import get_session
from db.models import Skill
from sqlalchemy import select, and_

today = date.today()
day_start = datetime.combine(today, datetime.min.time())
day_end = day_start + timedelta(days=1)

with get_session() as session:
    skills = session.scalars(
        select(Skill)
        .where(and_(Skill.first_seen_at >= day_start, Skill.first_seen_at < day_end))
        .order_by(Skill.first_seen_at.desc())
        .limit(20)
    ).all()
    for s in skills:
        print(s.canonical_name, s.author)
```

### 8. Start MCP server (for integration with other agents)
```bash
python -m skill_report.mcp_server
```

## Key files
| File | Purpose |
|------|---------|
| `pipeline/scheduler.py` | Main pipeline entry point |
| `scrapers/clawhub.py` | ClawHub JSON API scraper |
| `scrapers/skills_sh.py` | skills.sh HTML scraper |
| `pipeline/dedup.py` | Cross-platform dedup logic |
| `pipeline/metrics.py` | Normalized scoring formulas |
| `report/generator.py` | HTML report generator |
| `db/models.py` | SQLAlchemy models |
| `skillreport.db` | SQLite database (local dev) |

## Platform names (for --platform flag)
- `clawhub` — https://clawhub.ai (JSON API, ~56K skills)
- `skills_sh` — https://skills.sh (HTML leaderboard, ~189 skills)

## Important notes
- A full ClawHub scrape takes ~25–30 min (562 pages × 2s delay)
- Use `--dry-run` for quick verification (3 pages only)
- First run of each platform is "baseline day" — new_count = 0 by design
- ClawHub `sort=downloads` is set so rank ≈ popularity order
- Reports are written to `./reports/{date}.html`
