from datetime import date, datetime
from typing import Optional
from sqlalchemy import select, and_, func
from sqlalchemy.orm import Session
from db.models import Skill, SkillPlatformListing, DailyStat, DailySummary, Platform


def get_or_create_skill(
    session: Session,
    fingerprint: str,
    canonical_name: str,
    github_url: Optional[str] = None,
    author: Optional[str] = None,
    category: Optional[str] = None,
    description: Optional[str] = None,
    first_seen_at: Optional[datetime] = None,
) -> tuple[Skill, bool]:
    """Return (skill, created). created=True if a new row was inserted."""
    skill = session.scalar(select(Skill).where(Skill.fingerprint == fingerprint))
    if skill:
        return skill, False

    skill = Skill(
        canonical_name=canonical_name,
        fingerprint=fingerprint,
        github_url=github_url,
        author=author,
        category=category,
        description=description,
        first_seen_at=first_seen_at or datetime.utcnow(),
    )
    session.add(skill)
    session.flush()
    return skill, True


def upsert_daily_stat(
    session: Session,
    skill_id: str,
    platform_id: int,
    stat_date: date,
    downloads: Optional[int] = None,
    installs: Optional[int] = None,
    stars: Optional[int] = None,
    rank: Optional[int] = None,
    raw_score: Optional[float] = None,
    normalized_score: Optional[float] = None,
) -> DailyStat:
    """Insert or update the daily stat row for a skill+platform+date triple."""
    stat = session.scalar(
        select(DailyStat).where(
            and_(
                DailyStat.skill_id == skill_id,
                DailyStat.platform_id == platform_id,
                DailyStat.stat_date == stat_date,
            )
        )
    )
    if stat is None:
        stat = DailyStat(skill_id=skill_id, platform_id=platform_id, stat_date=stat_date)
        session.add(stat)

    stat.downloads = downloads
    stat.installs = installs
    stat.stars = stars
    stat.rank = rank
    stat.raw_score = raw_score
    stat.normalized_score = normalized_score
    session.flush()
    return stat


def get_skills_not_in_today(
    session: Session, platform_id: int, today: date
) -> list[Skill]:
    """Return skills that had stats yesterday but have no stat row for today on this platform."""
    from datetime import timedelta
    yesterday = today - timedelta(days=1)

    yesterday_ids = select(DailyStat.skill_id).where(
        and_(DailyStat.platform_id == platform_id, DailyStat.stat_date == yesterday)
    )
    today_ids = select(DailyStat.skill_id).where(
        and_(DailyStat.platform_id == platform_id, DailyStat.stat_date == today)
    )
    stmt = select(Skill).where(
        and_(Skill.id.in_(yesterday_ids), Skill.id.notin_(today_ids))
    )
    return list(session.scalars(stmt).all())


def get_top_skills_by_date(
    session: Session, stat_date: date, limit: int = 50
) -> list[DailyStat]:
    """Return up to `limit` DailyStat rows for the given date, ordered by normalized_score desc."""
    stmt = (
        select(DailyStat)
        .where(DailyStat.stat_date == stat_date)
        .order_by(DailyStat.normalized_score.desc().nulls_last())
        .limit(limit)
    )
    return list(session.scalars(stmt).all())


def get_platform_by_name(session: Session, name: str) -> Optional[Platform]:
    return session.scalar(select(Platform).where(Platform.name == name))


def get_skill_count_by_platform_and_date(
    session: Session, platform_id: int, stat_date: date
) -> int:
    return session.scalar(
        select(func.count()).select_from(DailyStat).where(
            and_(DailyStat.platform_id == platform_id, DailyStat.stat_date == stat_date)
        )
    ) or 0


def get_or_create_listing(
    session: Session,
    skill_id: str,
    platform_id: int,
    platform_skill_id: Optional[str] = None,
    platform_name: Optional[str] = None,
    listed_at: Optional[datetime] = None,
) -> tuple[SkillPlatformListing, bool]:
    listing = session.scalar(
        select(SkillPlatformListing).where(
            and_(
                SkillPlatformListing.skill_id == skill_id,
                SkillPlatformListing.platform_id == platform_id,
            )
        )
    )
    if listing:
        return listing, False

    listing = SkillPlatformListing(
        skill_id=skill_id,
        platform_id=platform_id,
        platform_skill_id=platform_skill_id,
        platform_name=platform_name,
        listed_at=listed_at,
        is_active=True,
    )
    session.add(listing)
    session.flush()
    return listing, True
