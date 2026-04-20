import uuid
from datetime import datetime, date
from typing import Optional
from sqlalchemy import (
    String, Text, Boolean, Integer, Float, Date, DateTime,
    ForeignKey, UniqueConstraint, JSON, func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Platform(Base):
    __tablename__ = "platforms"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    url: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    scrape_interval_hours: Mapped[int] = mapped_column(Integer, default=24, nullable=False)

    listings: Mapped[list["SkillPlatformListing"]] = relationship(back_populates="platform")
    daily_stats: Mapped[list["DailyStat"]] = relationship(back_populates="platform")


class Skill(Base):
    __tablename__ = "skills"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    canonical_name: Mapped[str] = mapped_column(Text, nullable=False)
    fingerprint: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    github_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    author: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    category: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    first_seen_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=func.now(), nullable=False
    )

    listings: Mapped[list["SkillPlatformListing"]] = relationship(back_populates="skill")
    daily_stats: Mapped[list["DailyStat"]] = relationship(back_populates="skill")


class SkillPlatformListing(Base):
    __tablename__ = "skill_platform_listings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    skill_id: Mapped[str] = mapped_column(String(36), ForeignKey("skills.id"), nullable=False)
    platform_id: Mapped[int] = mapped_column(Integer, ForeignKey("platforms.id"), nullable=False)
    platform_skill_id: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    platform_name: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    listed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    skill: Mapped["Skill"] = relationship(back_populates="listings")
    platform: Mapped["Platform"] = relationship(back_populates="listings")

    __table_args__ = (
        UniqueConstraint("skill_id", "platform_id", name="uq_skill_platform"),
    )


class DailyStat(Base):
    __tablename__ = "daily_stats"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    skill_id: Mapped[str] = mapped_column(String(36), ForeignKey("skills.id"), nullable=False)
    platform_id: Mapped[int] = mapped_column(Integer, ForeignKey("platforms.id"), nullable=False)
    stat_date: Mapped[date] = mapped_column(Date, nullable=False)
    downloads: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    installs: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    stars: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    rank: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    raw_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    normalized_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    skill: Mapped["Skill"] = relationship(back_populates="daily_stats")
    platform: Mapped["Platform"] = relationship(back_populates="daily_stats")

    __table_args__ = (
        UniqueConstraint("skill_id", "platform_id", "stat_date", name="uq_daily_stat"),
    )


class DailySummary(Base):
    __tablename__ = "daily_summary"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    summary_date: Mapped[date] = mapped_column(Date, unique=True, nullable=False)
    total_new_skills: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    platform_breakdown: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    top50_skills: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    category_growth: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    cross_platform_dup_rate: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
