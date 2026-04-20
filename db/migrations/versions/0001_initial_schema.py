"""initial schema

Revision ID: 0001
Revises:
Create Date: 2026-04-19 00:00:00.000000

"""
from typing import Sequence, Union
import sqlalchemy as sa
from alembic import op

revision: str = "0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "platforms",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(64), unique=True, nullable=False),
        sa.Column("url", sa.Text, nullable=False),
        sa.Column("is_active", sa.Boolean, default=True, nullable=False),
        sa.Column("scrape_interval_hours", sa.Integer, default=24, nullable=False),
    )
    op.create_table(
        "skills",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("canonical_name", sa.Text, nullable=False),
        sa.Column("fingerprint", sa.Text, unique=True, nullable=False),
        sa.Column("github_url", sa.Text, nullable=True),
        sa.Column("author", sa.Text, nullable=True),
        sa.Column("category", sa.Text, nullable=True),
        sa.Column("description", sa.Text, nullable=True),
        sa.Column("first_seen_at", sa.DateTime, nullable=True),
        sa.Column("created_at", sa.DateTime, nullable=False),
    )
    op.create_table(
        "skill_platform_listings",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("skill_id", sa.String(36), sa.ForeignKey("skills.id"), nullable=False),
        sa.Column("platform_id", sa.Integer, sa.ForeignKey("platforms.id"), nullable=False),
        sa.Column("platform_skill_id", sa.Text, nullable=True),
        sa.Column("platform_name", sa.Text, nullable=True),
        sa.Column("listed_at", sa.DateTime, nullable=True),
        sa.Column("is_active", sa.Boolean, default=True, nullable=False),
        sa.UniqueConstraint("skill_id", "platform_id", name="uq_skill_platform"),
    )
    op.create_table(
        "daily_stats",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("skill_id", sa.String(36), sa.ForeignKey("skills.id"), nullable=False),
        sa.Column("platform_id", sa.Integer, sa.ForeignKey("platforms.id"), nullable=False),
        sa.Column("stat_date", sa.Date, nullable=False),
        sa.Column("downloads", sa.Integer, nullable=True),
        sa.Column("installs", sa.Integer, nullable=True),
        sa.Column("stars", sa.Integer, nullable=True),
        sa.Column("rank", sa.Integer, nullable=True),
        sa.Column("raw_score", sa.Float, nullable=True),
        sa.Column("normalized_score", sa.Float, nullable=True),
        sa.UniqueConstraint("skill_id", "platform_id", "stat_date", name="uq_daily_stat"),
    )
    op.create_table(
        "daily_summary",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("summary_date", sa.Date, unique=True, nullable=False),
        sa.Column("total_new_skills", sa.Integer, default=0, nullable=False),
        sa.Column("platform_breakdown", sa.JSON, nullable=True),
        sa.Column("top50_skills", sa.JSON, nullable=True),
        sa.Column("category_growth", sa.JSON, nullable=True),
        sa.Column("cross_platform_dup_rate", sa.Float, nullable=True),
    )


def downgrade() -> None:
    op.drop_table("daily_summary")
    op.drop_table("daily_stats")
    op.drop_table("skill_platform_listings")
    op.drop_table("skills")
    op.drop_table("platforms")
