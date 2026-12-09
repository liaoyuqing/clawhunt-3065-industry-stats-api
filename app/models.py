"""两张业务表：快照头 industry_snapshot 与方向明细 industry_snapshot_item。

两者都带统一业务字段 id(UUID)、org_id、site_id、created_at、created_by、updated_at、
deleted_at（软删除）。明细表只存方向级汇总计数，不存任何企业级信息。
"""

from __future__ import annotations

import uuid
from datetime import date, datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    PrimaryKeyConstraint,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class IndustrySnapshot(Base):
    """一份产业方向统计快照。同一站点同一天允许存在多份，靠 created_at 定序。"""

    __tablename__ = "industry_snapshot"
    __table_args__ = (
        PrimaryKeyConstraint("id", name="pk_industry_snapshot"),
        Index(
            "ix_industry_snapshot_site_published_date",
            "site_id",
            "published",
            "snapshot_date",
        ),
        CheckConstraint(
            "total_member_companies >= 0", name="ck_industry_snapshot_total_non_negative"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    site_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    snapshot_date: Mapped[date] = mapped_column(Date, nullable=False)
    published: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    total_member_companies: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    methodology: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    items: Mapped[list["IndustrySnapshotItem"]] = relationship(
        back_populates="snapshot",
        cascade="all, delete-orphan",
        order_by="IndustrySnapshotItem.industry_code",
    )


class IndustrySnapshotItem(Base):
    """快照里的一个产业方向。少于阈值的方向已在写入时并入 other，不保留原始明细。"""

    __tablename__ = "industry_snapshot_item"
    __table_args__ = (
        PrimaryKeyConstraint("id", name="pk_industry_snapshot_item"),
        Index("ix_industry_snapshot_item_snapshot_id", "snapshot_id"),
        CheckConstraint(
            "member_company_count >= 0",
            name="ck_industry_snapshot_item_count_non_negative",
        ),
        UniqueConstraint(
            "snapshot_id", "industry_code", name="uq_industry_snapshot_item_snapshot_code"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    site_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    snapshot_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("industry_snapshot.id", name="fk_industry_snapshot_item_snapshot_id"),
        nullable=False,
    )
    industry_code: Mapped[str] = mapped_column(String(32), nullable=False)
    industry_name: Mapped[str] = mapped_column(String(64), nullable=False)
    member_company_count: Mapped[int] = mapped_column(Integer, nullable=False)
    is_merged: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    snapshot: Mapped[IndustrySnapshot] = relationship(back_populates="items")
