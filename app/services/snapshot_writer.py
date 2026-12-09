"""快照写入：合并口径唯一落地点，供数据同步脚本与种子数据复用。

读接口不写库，也不做合并；合并后的方向才是库里的唯一事实，因此公开接口
不可能把「少于 5 家」的方向单独吐出来。
"""

from __future__ import annotations

import uuid
from datetime import date

from sqlalchemy.orm import Session

from app.models import IndustrySnapshot, IndustrySnapshotItem
from app.services.merging import (
    MERGE_THRESHOLD,
    DirectionCount,
    MergedDirection,
    merge_small_directions,
)

DEFAULT_METHODOLOGY = (
    "统计对象为在籍会员企业；每日更新；少于 5 家的方向合并为其他。"
)


class SnapshotWriteError(ValueError):
    """快照入参不合法。"""


def build_snapshot(
    session: Session,
    *,
    org_id: uuid.UUID,
    site_id: uuid.UUID,
    snapshot_date: date,
    directions: list[DirectionCount],
    published: bool = False,
    methodology: str = DEFAULT_METHODOLOGY,
    created_by: uuid.UUID | None = None,
    threshold: int = MERGE_THRESHOLD,
) -> IndustrySnapshot:
    """写入一份快照头与若干方向明细（已按阈值合并）。"""
    if not methodology.strip():
        raise SnapshotWriteError("methodology 不能为空")
    merged: list[MergedDirection] = merge_small_directions(directions, threshold=threshold)
    total = sum(direction.member_company_count for direction in directions)
    if total < 0:
        raise SnapshotWriteError("会员企业合计不能为负")

    snapshot = IndustrySnapshot(
        org_id=org_id,
        site_id=site_id,
        snapshot_date=snapshot_date,
        published=published,
        total_member_companies=total,
        methodology=methodology.strip(),
        created_by=created_by,
    )
    snapshot.items = [
        IndustrySnapshotItem(
            org_id=org_id,
            site_id=site_id,
            industry_code=item.industry_code,
            industry_name=item.industry_name,
            member_company_count=item.member_company_count,
            is_merged=item.is_merged,
            created_by=created_by,
        )
        for item in merged
    ]
    session.add(snapshot)
    session.flush()
    return snapshot
