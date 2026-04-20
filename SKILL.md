---
name: ai-skill-daily-report
description: >
  Daily intelligence report on the AI Agent Skill ecosystem.
  Scrapes ClawHub, skills.sh and 4 other marketplaces every 24 hours,
  deduplicates cross-platform entries, computes normalized popularity scores,
  and surfaces the Top-50 trending skills with platform breakdowns.
  Ask it: "what new AI skills appeared today?", "show me the top skills",
  or "run today's report".
version: 1.0.0
author: skill-report-bot
license: MIT

metadata:
  openclaw:
    requires:
      bins: [python3]
      env:
        - name: DATABASE_URL
          description: "SQLite (default) or PostgreSQL connection string"
          default: "sqlite:///./skillreport.db"
        - name: SCRAPE_START_HOUR
          description: "Hour of day to run daily scrape (0-23)"
          default: "2"
      optional_env:
        - name: REPORT_OUTPUT_DIR
          description: "Directory to write HTML reports to"
          default: "./reports"
    entry_points:
      scrape: "python -m pipeline.scheduler --run-now"
      report: "python -c 'from report.generator import generate_daily_report, render_html_report; render_html_report(generate_daily_report())'"
      mcp: "python -m skill_report.mcp_server"
---

# AI Skill Daily Report

Track and analyze the global AI Agent Skill ecosystem across 6 major
marketplaces. Know what skills are trending, which ones just appeared,
and which authors are shipping the most.

## What this skill can do

| Command | What happens |
|---------|-------------|
| "show today's report" | Returns today's summary: new skill counts + Top-50 chart data |
| "what are the top 10 skills right now?" | Queries the DB and returns ranked list with scores |
| "any new skills today?" | Returns skills first seen in the last 24 h |
| "run the scrape" | Triggers a full pipeline run (2–3 min with dry_run, ~30 min full) |
| "show report for 2026-04-18" | Returns the report for a specific date |
| "top skills on ClawHub" | Filters the leaderboard by platform |

## MCP tools exposed

When running as an MCP server (`python -m skill_report.mcp_server`):

- **`get_daily_report(date?)`** — full report dict for a given date
- **`get_top_skills(date?, limit?, platform?)`** — ranked skill list
- **`get_new_skills(date?, platform?)`** — skills first seen on that date
- **`get_platform_stats(date?)`** — per-platform breakdown
- **`run_scrape(date?, platform?, dry_run?)`** — trigger pipeline (dry_run=True by default)

## Quick start

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Initialise DB and seed platforms
python db/init_db.py

# 3. Run a dry-run scrape to verify connectivity
python -m pipeline.scheduler --run-now --dry-run

# 4. Full scrape + report
python -m pipeline.scheduler --run-now
python -c "from report.generator import generate_daily_report, render_html_report; render_html_report(generate_daily_report())"

# 5. (Optional) Start MCP server for agent use
python -m skill_report.mcp_server
```

## Data sources

- [ClawHub](https://clawhub.ai) — JSON API, cursor-paginated
- [skills.sh](https://skills.sh) — HTML leaderboard, server-rendered
- LobeHub, SkillsMP, agentskill.sh, AI Skill Market *(Phase 2)*

## Scoring methodology

Skills with real download/install/star data use log10 normalization
(`min(100, log10(x+1)/log10(max+1)*100)`). Skills from platforms that
don't expose stats fall back to log10 rank-position scoring within their
platform list, meaningful when the list is sorted by popularity.
