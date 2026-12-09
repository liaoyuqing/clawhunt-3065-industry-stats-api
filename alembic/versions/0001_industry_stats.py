"""产业方向统计两表

Revision ID: 0001_industry_stats
Revises:
Create Date: 2026-12-09 10:00:00
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0001_industry_stats"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "industry_snapshot",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("site_id", sa.Uuid(), nullable=False),
        sa.Column("snapshot_date", sa.Date(), nullable=False),
        sa.Column("published", sa.Boolean(), nullable=False),
        sa.Column("total_member_companies", sa.Integer(), nullable=False),
        sa.Column("methodology", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "total_member_companies >= 0", name="ck_industry_snapshot_total_non_negative"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_industry_snapshot"),
    )
    op.create_index(
        "ix_industry_snapshot_site_published_date",
        "industry_snapshot",
        ["site_id", "published", "snapshot_date"],
        unique=False,
    )

    op.create_table(
        "industry_snapshot_item",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("site_id", sa.Uuid(), nullable=False),
        sa.Column("snapshot_id", sa.Uuid(), nullable=False),
        sa.Column("industry_code", sa.String(length=32), nullable=False),
        sa.Column("industry_name", sa.String(length=64), nullable=False),
        sa.Column("member_company_count", sa.Integer(), nullable=False),
        sa.Column("is_merged", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "member_company_count >= 0", name="ck_industry_snapshot_item_count_non_negative"
        ),
        sa.ForeignKeyConstraint(
            ["snapshot_id"],
            ["industry_snapshot.id"],
            name="fk_industry_snapshot_item_snapshot_id",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_industry_snapshot_item"),
        sa.UniqueConstraint(
            "snapshot_id",
            "industry_code",
            name="uq_industry_snapshot_item_snapshot_code",
        ),
    )
    op.create_index(
        "ix_industry_snapshot_item_snapshot_id",
        "industry_snapshot_item",
        ["snapshot_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_industry_snapshot_item_snapshot_id", table_name="industry_snapshot_item")
    op.drop_table("industry_snapshot_item")
    op.drop_index("ix_industry_snapshot_site_published_date", table_name="industry_snapshot")
    op.drop_table("industry_snapshot")
