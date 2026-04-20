"""Daily report data aggregation and HTML rendering."""

import os
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Optional

from jinja2 import Environment, FileSystemLoader, select_autoescape
from loguru import logger
from sqlalchemy import select, func

from db.models import DailySummary, DailyStat, Skill, Platform
from db.session import get_session
from db.queries import get_top_skills_by_date

TEMPLATE_DIR = Path(__file__).parent / "templates"


def generate_daily_report(report_date: Optional[date] = None) -> dict:
    """
    Aggregate data for the given date and return a report dict.

    Returns:
        {
          "date": "2026-04-19",
          "is_baseline": False,
          "total_new_skills": 42,
          "platform_breakdown": {"clawhub": 12, "skills_sh": 30},
          "top50": [...],
          "generated_at": "...",
        }
    """
    report_date = report_date or date.today()

    with get_session() as session:
        summary = session.scalar(
            select(DailySummary).where(DailySummary.summary_date == report_date)
        )

        is_baseline = summary is None or summary.total_new_skills == 0
        platform_breakdown = (summary.platform_breakdown or {}) if summary else {}
        total_new = (summary.total_new_skills or 0) if summary else 0

        top_stats = get_top_skills_by_date(session, report_date, limit=50)
        top50 = _enrich_top_stats(session, top_stats)

    return {
        "date": report_date.isoformat(),
        "is_baseline": is_baseline,
        "total_new_skills": total_new,
        "platform_breakdown": platform_breakdown,
        "top50": top50,
        "generated_at": datetime.utcnow().isoformat() + "Z",
    }


def _enrich_top_stats(session, stats: list[DailyStat]) -> list[dict]:
    result = []
    for s in stats:
        skill = session.get(Skill, s.skill_id)
        platform = session.get(Platform, s.platform_id)
        result.append({
            "skill_id": s.skill_id,
            "name": skill.canonical_name if skill else "unknown",
            "author": skill.author if skill else None,
            "category": skill.category if skill else None,
            "github_url": skill.github_url if skill else None,
            "platform": platform.name if platform else None,
            "normalized_score": s.normalized_score,
            "downloads": s.downloads,
            "installs": s.installs,
            "stars": s.stars,
            "rank": s.rank,
        })
    return result


def render_html_report(data: dict) -> str:
    """Render report data to HTML via Jinja2 and save to REPORT_OUTPUT_DIR."""
    env = Environment(
        loader=FileSystemLoader(str(TEMPLATE_DIR)),
        autoescape=select_autoescape(["html"]),
    )
    template = env.get_template("daily.html")
    html = template.render(**data)

    output_dir = Path(os.getenv("REPORT_OUTPUT_DIR", "./reports"))
    output_dir.mkdir(parents=True, exist_ok=True)
    out_path = output_dir / f"{data['date']}.html"
    out_path.write_text(html, encoding="utf-8")
    logger.info(f"Report written to {out_path}")
    return html
