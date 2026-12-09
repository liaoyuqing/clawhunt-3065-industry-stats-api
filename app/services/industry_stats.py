"""只读聚合服务：最新已发布快照、月度趋势、方向明细与万分比份额。"""

from __future__ import annotations

import uuid
from datetime import date
from typing import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import IndustrySnapshot, IndustrySnapshotItem
from app.services.merging import apportion_share_bp

MIN_MONTHS = 1
MAX_MONTHS = 24
MONTH_FORMAT = "%Y-%m"


def _published_filter():
    return (IndustrySnapshot.published.is_(True), IndustrySnapshot.deleted_at.is_(None))


def latest_published_snapshot(session: Session) -> IndustrySnapshot | None:
    """最新一份已发布快照；同日多份时取最后写入的那份。"""
    stmt = (
        select(IndustrySnapshot)
        .where(*_published_filter())
        .order_by(
            IndustrySnapshot.snapshot_date.desc(),
            IndustrySnapshot.created_at.desc(),
            IndustrySnapshot.id.desc(),
        )
        .limit(1)
    )
    return session.scalars(stmt).first()


def snapshot_items(session: Session, snapshot_id: uuid.UUID) -> list[IndustrySnapshotItem]:
    """方向明细：计数从大到小，同数按编码升序，保证分页外也稳定。"""
    stmt = (
        select(IndustrySnapshotItem)
        .where(
            IndustrySnapshotItem.snapshot_id == snapshot_id,
            IndustrySnapshotItem.deleted_at.is_(None),
        )
        .order_by(
            IndustrySnapshotItem.member_company_count.desc(),
            IndustrySnapshotItem.industry_code.asc(),
        )
    )
    return list(session.scalars(stmt).all())


def share_bp_values(
    counts: Iterable[int], total_member_companies: int
) -> list[int]:
    """按快照合计换算万分比；合计与明细不一致时以明细之和为准，避免份额溢出。"""
    values = list(counts)
    denominator = total_member_companies if total_member_companies > 0 else sum(values)
    if sum(values) > denominator:
        denominator = sum(values)
    return apportion_share_bp(values, denominator=denominator)


def to_items_payload(
    items: Iterable[IndustrySnapshotItem], total_member_companies: int
) -> list[dict]:
    ordered = list(items)
    shares = share_bp_values([item.member_company_count for item in ordered], total_member_companies)
    return [
        {
            "industry_code": item.industry_code,
            "industry_name": item.industry_name,
            "member_company_count": item.member_company_count,
            "share_bp": share,
            "is_merged": item.is_merged,
        }
        for item, share in zip(ordered, shares)
    ]


def snapshot_payload(session: Session, snapshot: IndustrySnapshot) -> dict:
    items = snapshot_items(session, snapshot.id)
    return {
        "snapshot_date": snapshot.snapshot_date,
        "total_member_companies": snapshot.total_member_companies,
        "items": to_items_payload(items, snapshot.total_member_companies),
        "methodology": snapshot.methodology,
    }


def shift_months(anchor: date, delta: int) -> date:
    """把某月 1 号前后移动 delta 个月，返回目标月 1 号。"""
    month_index = anchor.year * 12 + (anchor.month - 1) + delta
    return date(month_index // 12, month_index % 12 + 1, 1)


def month_window(anchor: date, months: int) -> tuple[date, date]:
    """以 anchor 所在月为最后一个月，返回 [起始月 1 号, 结束月次月 1 号) 区间。"""
    if not MIN_MONTHS <= months <= MAX_MONTHS:
        raise ValueError(f"months 必须在 {MIN_MONTHS}-{MAX_MONTHS} 之间")
    start = shift_months(anchor.replace(day=1), -(months - 1))
    end = shift_months(anchor.replace(day=1), 1)
    return start, end


def _group_items(
    session: Session, snapshot_ids: list[uuid.UUID]
) -> dict[uuid.UUID, list[IndustrySnapshotItem]]:
    grouped: dict[uuid.UUID, list[IndustrySnapshotItem]] = {sid: [] for sid in snapshot_ids}
    if not snapshot_ids:
        return grouped
    stmt = (
        select(IndustrySnapshotItem)
        .where(
            IndustrySnapshotItem.snapshot_id.in_(snapshot_ids),
            IndustrySnapshotItem.deleted_at.is_(None),
        )
        .order_by(
            IndustrySnapshotItem.member_company_count.desc(),
            IndustrySnapshotItem.industry_code.asc(),
        )
    )
    for item in session.scalars(stmt).all():
        grouped[item.snapshot_id].append(item)
    return grouped


def history_payload(session: Session, months: int) -> list[dict]:
    """近 months 个自然月（以最新已发布快照所在月为最后一个月），每月取最后一份已发布快照。"""
    anchor_snapshot = latest_published_snapshot(session)
    if anchor_snapshot is None:
        return []
    start, end = month_window(anchor_snapshot.snapshot_date, months)
    stmt = (
        select(IndustrySnapshot)
        .where(
            *_published_filter(),
            IndustrySnapshot.snapshot_date >= start,
            IndustrySnapshot.snapshot_date < end,
        )
        .order_by(
            IndustrySnapshot.snapshot_date.asc(),
            IndustrySnapshot.created_at.asc(),
            IndustrySnapshot.id.asc(),
        )
    )
    last_by_month: dict[str, IndustrySnapshot] = {}
    for snapshot in session.scalars(stmt).all():
        last_by_month[snapshot.snapshot_date.strftime(MONTH_FORMAT)] = snapshot

    ordered = [last_by_month[key] for key in sorted(last_by_month)]
    grouped = _group_items(session, [snapshot.id for snapshot in ordered])
    return [
        {
            "month": month,
            "snapshot_date": snapshot.snapshot_date,
            "total_member_companies": snapshot.total_member_companies,
            "items": to_items_payload(
                grouped[snapshot.id], snapshot.total_member_companies
            ),
        }
        for month, snapshot in zip(sorted(last_by_month), ordered)
    ]
