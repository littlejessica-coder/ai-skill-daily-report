"""
Main pipeline entry point.

Usage:
    python -m pipeline.scheduler --run-now
    python -m pipeline.scheduler --schedule
    python -m pipeline.scheduler --run-now --platform clawhub
    python -m pipeline.scheduler --run-now --platform clawhub --dry-run
    python -m pipeline.scheduler --run-now --date 2026-04-19
"""

import argparse
import os
import sys
import time
from datetime import date, datetime, timedelta
from typing import Optional

import schedule
from dotenv import load_dotenv
from loguru import logger
from sqlalchemy.orm import Session

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
load_dotenv()

from db.models import Base, DailySummary, Platform
from db.session import get_engine, get_session
from db.queries import (
    get_platform_by_name,
    get_top_skills_by_date,
    get_or_create_listing,
    upsert_daily_stat,
)
from pipeline.dedup import find_or_create_canonical
from pipeline.metrics import compute_normalized_score, compute_rank_score, pick_raw_metric
from scrapers.base import RawSkill

SCRAPER_REGISTRY: dict[str, str] = {
    "clawhub":        "scrapers.clawhub:ClawHubScraper",
    "skills_sh":      "scrapers.skills_sh:SkillsShScraper",
    # Phase 2 scrapers added here
}

PLATFORM_ORDER = ["clawhub", "skills_sh"]
INTER_PLATFORM_SLEEP = 30  # seconds between platforms


# ------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------

def _load_scraper(name: str, dry_run: bool):
    module_path, class_name = SCRAPER_REGISTRY[name].split(":")
    import importlib
    mod = importlib.import_module(module_path)
    cls = getattr(mod, class_name)
    return cls(dry_run=dry_run)


def _is_baseline_day(session: Session, platform_id: int) -> bool:
    """True if we have NO daily_stats rows for this platform yet."""
    from sqlalchemy import select, func
    from db.models import DailyStat
    count = session.scalar(
        select(func.count()).select_from(DailyStat).where(DailyStat.platform_id == platform_id)
    )
    return (count or 0) == 0


def _persist_skills(
    session: Session,
    skills: list[RawSkill],
    platform: Platform,
    stat_date: date,
    max_raw: float,
) -> int:
    total = len(skills)
    new_count = 0
    for rank, raw in enumerate(skills, start=1):
        skill, created = find_or_create_canonical(raw, session)
        if created:
            new_count += 1

        get_or_create_listing(
            session,
            skill_id=skill.id,
            platform_id=platform.id,
            platform_skill_id=raw.platform_skill_id,
            platform_name=raw.name,
            listed_at=raw.listed_at,
        )

        raw_metric = pick_raw_metric(raw.downloads, raw.installs, raw.stars)
        if raw_metric is not None:
            norm_score = compute_normalized_score(raw_metric, max_raw)
        else:
            # Platform provides no download/install/stars — fall back to rank position.
            # Meaningful when the bulk fetch is sorted by popularity (sort=downloads).
            norm_score = compute_rank_score(rank, total)

        upsert_daily_stat(
            session,
            skill_id=skill.id,
            platform_id=platform.id,
            stat_date=stat_date,
            downloads=raw.downloads,
            installs=raw.installs,
            stars=raw.stars,
            rank=rank,
            raw_score=raw_metric,
            normalized_score=norm_score,
        )
    return new_count


def _compute_max_raw(skills: list[RawSkill]) -> float:
    vals = [
        pick_raw_metric(s.downloads, s.installs, s.stars)
        for s in skills
        if pick_raw_metric(s.downloads, s.installs, s.stars) is not None
    ]
    return float(max(vals)) if vals else 1.0


# ------------------------------------------------------------------
# Main scrape loop
# ------------------------------------------------------------------

def run_daily_scrape(
    target_date: Optional[date] = None,
    platforms: Optional[list[str]] = None,
    dry_run: bool = False,
) -> None:
    target_date = target_date or date.today()
    platforms = platforms or PLATFORM_ORDER

    logger.info(f"=== Daily scrape started for {target_date} ===")

    # Ensure tables exist
    Base.metadata.create_all(get_engine())

    platform_new_counts: dict[str, int] = {}
    any_baseline = False

    for idx, platform_name in enumerate(platforms):
        if platform_name not in SCRAPER_REGISTRY:
            logger.warning(f"No scraper registered for '{platform_name}', skipping")
            continue

        if idx > 0:
            logger.info(f"Sleeping {INTER_PLATFORM_SLEEP}s before next platform...")
            time.sleep(INTER_PLATFORM_SLEEP)

        with get_session() as session:
            platform = get_platform_by_name(session, platform_name)
            if platform is None:
                logger.error(f"Platform '{platform_name}' not in DB. Run db/init_db.py first.")
                continue

            is_baseline = _is_baseline_day(session, platform.id)
            if is_baseline:
                any_baseline = True
                logger.info(f"[{platform_name}] BASELINE day — data will not count as new skills")

        logger.info(f"[{platform_name}] Starting scrape...")
        try:
            with _load_scraper(platform_name, dry_run) as scraper:
                skills = scraper.fetch_all_skills()
        except Exception as exc:
            logger.error(f"[{platform_name}] scraper raised: {exc}")
            platform_new_counts[platform_name] = 0
            continue

        if dry_run:
            logger.info(f"[{platform_name}] DRY RUN — skipping DB write ({len(skills)} skills)")
            platform_new_counts[platform_name] = 0
            continue

        max_raw = _compute_max_raw(skills)

        with get_session() as session:
            platform = get_platform_by_name(session, platform_name)
            new_count = _persist_skills(session, skills, platform, target_date, max_raw)

        platform_new_counts[platform_name] = 0 if is_baseline else new_count
        logger.info(f"[{platform_name}] saved {len(skills)} skills, {new_count} new")

    if not dry_run:
        _write_daily_summary(target_date, platform_new_counts, any_baseline)

    if any_baseline:
        msg = "\n[BASELINE] First run: today's data is the baseline, no new-skill count. Reports start tomorrow.\n"
        sys.stdout.buffer.write(msg.encode("utf-8"))
        sys.stdout.flush()

    logger.info(f"=== Daily scrape complete: {platform_new_counts} ===")


def _write_daily_summary(
    target_date: date,
    platform_new_counts: dict[str, int],
    is_baseline: bool,
) -> None:
    total_new = sum(platform_new_counts.values())

    with get_session() as session:
        from sqlalchemy import select
        existing = session.scalar(
            select(DailySummary).where(DailySummary.summary_date == target_date)
        )
        if existing is None:
            existing = DailySummary(summary_date=target_date)
            session.add(existing)

        existing.total_new_skills = total_new
        existing.platform_breakdown = platform_new_counts

        top_stats = get_top_skills_by_date(session, target_date, limit=50)
        existing.top50_skills = [
            {"skill_id": s.skill_id, "normalized_score": s.normalized_score, "rank": s.rank}
            for s in top_stats
        ]

    logger.info(f"DailySummary written for {target_date}: total_new={total_new}")


# ------------------------------------------------------------------
# CLI
# ------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(description="AI Skill daily scrape pipeline")
    parser.add_argument("--run-now", action="store_true", help="Run once immediately")
    parser.add_argument("--schedule", action="store_true", help="Run on cron (daily at SCRAPE_START_HOUR)")
    parser.add_argument("--platform", help="Only run this platform (comma-separated)")
    parser.add_argument("--date", help="Override target date (YYYY-MM-DD)")
    parser.add_argument("--dry-run", action="store_true", help="Print results, do not write to DB")
    args = parser.parse_args()

    platforms = [p.strip() for p in args.platform.split(",")] if args.platform else None
    target_date = date.fromisoformat(args.date) if args.date else None

    if args.run_now:
        run_daily_scrape(target_date=target_date, platforms=platforms, dry_run=args.dry_run)

    elif args.schedule:
        start_hour = int(os.getenv("SCRAPE_START_HOUR", "2"))
        logger.info(f"Scheduler started — will run daily at {start_hour:02d}:00")
        schedule.every().day.at(f"{start_hour:02d}:00").do(run_daily_scrape)
        while True:
            schedule.run_pending()
            time.sleep(60)

    else:
        parser.print_help()


if __name__ == "__main__":
    main()
