"""测试数据工厂：只造虚构的会员空间站点、方向与计数。"""

from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.models import IndustrySnapshot
from app.services.merging import DirectionCount
from app.services.snapshot_writer import DEFAULT_METHODOLOGY, build_snapshot
from tests.conftest import ORG_ID, SITE_ID

UTC = timezone.utc

# 虚构的方向目录：编码沿用国民经济行业分类门类的写法，名称与计数全部虚构。
DIRECTION_NAMES = {
    "C35": "装备制造",
    "I65": "软件与信息服务",
    "M73": "研发设计",
    "F51": "批发贸易",
    "L72": "商务服务",
    "R90": "文化创意",
    "G54": "仓储物流",
    "E50": "建筑安装",
    "Q84": "教育服务",
}


def directions(*counts: int) -> list[DirectionCount]:
    """按固定顺序把计数配到方向目录上，测试里只关心数字。"""
    codes = list(DIRECTION_NAMES)
    if len(counts) > len(codes):
        raise ValueError("方向目录不够用")
    return [
        DirectionCount(industry_code=codes[index], industry_name=DIRECTION_NAMES[codes[index]],
                       member_company_count=count)
        for index, count in enumerate(counts)
    ]


def make_snapshot(
    session: Session,
    *,
    snapshot_date: date,
    counts: tuple[int, ...] = (42, 31, 14, 9, 5, 3, 2, 1),
    published: bool = True,
    methodology: str = DEFAULT_METHODOLOGY,
    created_at: datetime | None = None,
    deleted_at: datetime | None = None,
    org_id: uuid.UUID = ORG_ID,
    site_id: uuid.UUID = SITE_ID,
) -> IndustrySnapshot:
    snapshot = build_snapshot(
        session,
        org_id=org_id,
        site_id=site_id,
        snapshot_date=snapshot_date,
        directions=directions(*counts),
        published=published,
        methodology=methodology,
    )
    if created_at is not None:
        snapshot.created_at = created_at
    if deleted_at is not None:
        snapshot.deleted_at = deleted_at
    session.commit()
    return snapshot


def monthly_snapshots(
    session: Session, *, months: int, anchor: date = date(2026, 11, 30), start_index: int = 0
) -> list[IndustrySnapshot]:
    """从 anchor 往前造 months 个自然月，每月一份已发布快照。"""
    created = []
    for offset in range(months):
        point = month_start(anchor, -(start_index + offset))
        created.append(
            make_snapshot(
                session,
                snapshot_date=point + timedelta(days=25),
                counts=(40 + offset, 20 + offset, 8, 3),
            )
        )
    return created


def month_start(anchor: date, delta: int) -> date:
    index = anchor.year * 12 + (anchor.month - 1) + delta
    return date(index // 12, index % 12 + 1, 1)
