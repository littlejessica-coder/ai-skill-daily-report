"""
AI Skill Daily Report — MCP Server
====================================
Exposes the pipeline data as MCP tools so any MCP-compatible agent
(Claude, Cursor, etc.) can query reports, top skills, and trigger scrapes.

Usage:
    python -m skill_report.mcp_server

Then add to your Claude / MCP client config:
    {
      "mcpServers": {
        "skill-report": {
          "command": "python",
          "args": ["-m", "skill_report.mcp_server"],
          "cwd": "/path/to/project20260418"
        }
      }
    }
"""

import os
import sys
from datetime import date, datetime, timedelta
from typing import Optional

# Ensure project root is importable
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from dotenv import load_dotenv
load_dotenv()

from mcp.server.fastmcp import FastMCP
from loguru import logger
from sqlalchemy import select, and_, func

from db.session import get_session
from db.models import Skill, DailyStat, DailySummary, Platform, SkillPlatformListing
from db.queries import get_top_skills_by_date, get_platform_by_name

mcp = FastMCP(
    name="ai-skill-daily-report",
    instructions=(
        "Query and generate AI Agent Skill ecosystem reports. "
        "Data covers ClawHub and skills.sh (Phase 1), with more platforms coming. "
        "Use get_daily_report() for a full summary, get_top_skills() for the leaderboard, "
        "or run_scrape() to refresh the data."
    ),
)


# ------------------------------------------------------------------
# Tool: get_daily_report
# ------------------------------------------------------------------

@mcp.tool()
def get_daily_report(report_date: Optional[str] = None) -> dict:
    """
    Return the daily report for a given date.

    Args:
        report_date: ISO date string like "2026-04-18". Defaults to today.

    Returns a dict with:
      - date, is_baseline, total_new_skills, platform_breakdown,
        top50 (list of skill dicts with name/author/score/platform),
        generated_at
    """
    target = _parse_date(report_date)

    with get_session() as session:
        summary = session.scalar(
            select(DailySummary).where(DailySummary.summary_date == target)
        )
        if summary is None:
            return {
                "date": target.isoformat(),
                "error": f"No report found for {target}. Run run_scrape() first.",
            }

        # Read all values inside session to avoid DetachedInstanceError
        is_baseline = (summary.total_new_skills or 0) == 0
        total_new = summary.total_new_skills or 0
        platform_breakdown = dict(summary.platform_breakdown or {})

        top_stats = get_top_skills_by_date(session, target, limit=50)
        top50 = _enrich_stats(session, top_stats)

    return {
        "date": target.isoformat(),
        "is_baseline": is_baseline,
        "total_new_skills": total_new,
        "platform_breakdown": platform_breakdown,
        "top50": top50,
        "generated_at": datetime.utcnow().isoformat() + "Z",
    }


# ------------------------------------------------------------------
# Tool: get_top_skills
# ------------------------------------------------------------------

@mcp.tool()
def get_top_skills(
    report_date: Optional[str] = None,
    limit: int = 20,
    platform: Optional[str] = None,
) -> list[dict]:
    """
    Return the top N skills by normalized popularity score.

    Args:
        report_date: ISO date string. Defaults to today.
        limit: Number of results to return (max 200).
        platform: Filter to a single platform, e.g. "clawhub" or "skills_sh".

    Each result includes: rank, name, author, category, platform,
    normalized_score (0-100), installs, downloads, stars.
    """
    target = _parse_date(report_date)
    limit = min(max(1, limit), 200)

    with get_session() as session:
        stmt = (
            select(DailyStat)
            .where(DailyStat.stat_date == target)
            .order_by(DailyStat.normalized_score.desc().nulls_last())
        )
        if platform:
            plat = get_platform_by_name(session, platform)
            if plat is None:
                return [{"error": f"Unknown platform '{platform}'"}]
            stmt = stmt.where(DailyStat.platform_id == plat.id)

        stmt = stmt.limit(limit)
        stats = list(session.scalars(stmt).all())
        return _enrich_stats(session, stats)


# ------------------------------------------------------------------
# Tool: get_new_skills
# ------------------------------------------------------------------

@mcp.tool()
def get_new_skills(
    report_date: Optional[str] = None,
    platform: Optional[str] = None,
    limit: int = 50,
) -> dict:
    """
    Return skills that were first seen on the given date.

    Args:
        report_date: ISO date string. Defaults to today.
        platform: Optionally filter by platform name.
        limit: Max number of results.

    Returns: { count, skills: [...] }
    """
    target = _parse_date(report_date)

    with get_session() as session:
        # Skills whose first_seen_at falls on this date
        day_start = datetime.combine(target, datetime.min.time())
        day_end = day_start + timedelta(days=1)

        stmt = select(Skill).where(
            and_(
                Skill.first_seen_at >= day_start,
                Skill.first_seen_at < day_end,
            )
        ).order_by(Skill.first_seen_at.desc()).limit(limit)

        if platform:
            plat = get_platform_by_name(session, platform)
            if plat:
                listed_ids = select(SkillPlatformListing.skill_id).where(
                    SkillPlatformListing.platform_id == plat.id
                )
                stmt = stmt.where(Skill.id.in_(listed_ids))

        skills = list(session.scalars(stmt).all())

        # Total count (without limit)
        count_stmt = select(func.count()).select_from(Skill).where(
            and_(
                Skill.first_seen_at >= day_start,
                Skill.first_seen_at < day_end,
            )
        )
        total = session.scalar(count_stmt) or 0

    return {
        "date": target.isoformat(),
        "total_new": total,
        "showing": len(skills),
        "skills": [
            {
                "name": s.canonical_name,
                "author": s.author,
                "category": s.category,
                "github_url": s.github_url,
                "first_seen_at": s.first_seen_at.isoformat() if s.first_seen_at else None,
            }
            for s in skills
        ],
    }


# ------------------------------------------------------------------
# Tool: get_platform_stats
# ------------------------------------------------------------------

@mcp.tool()
def get_platform_stats(report_date: Optional[str] = None) -> dict:
    """
    Return per-platform statistics for a given date.

    Args:
        report_date: ISO date string. Defaults to today.

    Returns a dict mapping platform name → { skill_count, avg_score, max_score, new_skills }.
    """
    target = _parse_date(report_date)

    with get_session() as session:
        stmt = (
            select(
                Platform.name,
                func.count(DailyStat.id).label("skill_count"),
                func.avg(DailyStat.normalized_score).label("avg_score"),
                func.max(DailyStat.normalized_score).label("max_score"),
            )
            .join(Platform, Platform.id == DailyStat.platform_id)
            .where(DailyStat.stat_date == target)
            .group_by(Platform.name)
        )
        rows = session.execute(stmt).all()

        summary = session.scalar(
            select(DailySummary).where(DailySummary.summary_date == target)
        )
        breakdown = dict(summary.platform_breakdown or {}) if summary else {}
        platform_stats = {
            row.name: {
                "skill_count": row.skill_count,
                "avg_score": round(row.avg_score, 2) if row.avg_score else None,
                "max_score": round(row.max_score, 2) if row.max_score else None,
                "new_skills": breakdown.get(row.name, 0),
            }
            for row in rows
        }

    return {
        "date": target.isoformat(),
        "platforms": platform_stats,
    }


# ------------------------------------------------------------------
# Tool: run_scrape
# ------------------------------------------------------------------

@mcp.tool()
def run_scrape(
    scrape_date: Optional[str] = None,
    platform: Optional[str] = None,
    dry_run: bool = True,
) -> dict:
    """
    Trigger a pipeline scrape. DRY RUN by default — set dry_run=False to write to DB.

    Args:
        scrape_date: ISO date string. Defaults to today.
        platform: Comma-separated platform names, e.g. "clawhub" or "clawhub,skills_sh".
                  Defaults to all configured platforms.
        dry_run: If True (default), print results without writing to DB.

    Returns: { status, message, platforms, date, dry_run }

    WARNING: A full scrape (dry_run=False) takes 25-30 minutes for ClawHub.
    """
    from pipeline.scheduler import run_daily_scrape

    target = _parse_date(scrape_date)
    platforms = [p.strip() for p in platform.split(",")] if platform else None

    logger.info(f"MCP: run_scrape date={target} platforms={platforms} dry_run={dry_run}")
    try:
        run_daily_scrape(target_date=target, platforms=platforms, dry_run=dry_run)
        return {
            "status": "ok",
            "message": "Scrape complete" + (" (dry run)" if dry_run else ""),
            "date": target.isoformat(),
            "platforms": platforms or "all",
            "dry_run": dry_run,
        }
    except Exception as exc:
        logger.error(f"MCP: run_scrape failed: {exc}")
        return {"status": "error", "message": str(exc)}


# ------------------------------------------------------------------
# Tool: generate_report_html
# ------------------------------------------------------------------

@mcp.tool()
def generate_report_html(report_date: Optional[str] = None) -> dict:
    """
    Render the HTML daily report and return its file path.

    Args:
        report_date: ISO date string. Defaults to today.

    Returns: { path, date, size_bytes }
    """
    from report.generator import generate_daily_report, render_html_report
    import os

    target = _parse_date(report_date)
    data = generate_daily_report(target)
    render_html_report(data)

    output_dir = os.getenv("REPORT_OUTPUT_DIR", "./reports")
    path = os.path.join(output_dir, f"{target.isoformat()}.html")
    size = os.path.getsize(path) if os.path.exists(path) else 0

    return {
        "date": target.isoformat(),
        "path": os.path.abspath(path),
        "size_bytes": size,
    }


# ------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------

def _parse_date(s: Optional[str]) -> date:
    if s is None:
        return date.today()
    return date.fromisoformat(s)


def _enrich_stats(session, stats: list[DailyStat]) -> list[dict]:
    result = []
    for s in stats:
        skill = session.get(Skill, s.skill_id)
        platform = session.get(Platform, s.platform_id)
        result.append({
            "name": skill.canonical_name if skill else "unknown",
            "author": skill.author if skill else None,
            "category": skill.category if skill else None,
            "github_url": skill.github_url if skill else None,
            "platform": platform.name if platform else None,
            "normalized_score": round(s.normalized_score, 2) if s.normalized_score else None,
            "rank": s.rank,
            "installs": s.installs,
            "downloads": s.downloads,
            "stars": s.stars,
        })
    return result


# ------------------------------------------------------------------
# Entry point
# ------------------------------------------------------------------

if __name__ == "__main__":
    mcp.run()
