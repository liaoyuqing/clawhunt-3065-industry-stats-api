"""纯函数用例：份额分配与合并口径，不建库、不连 PostgreSQL、不启动 FastAPI。"""

from __future__ import annotations

import uuid

from app.models import IndustrySnapshotItem
from app.services.industry_stats import share_bp_values, to_items_payload
from app.services.merging import (
    MERGE_THRESHOLD,
    OTHER_CODE,
    DirectionCount,
    apportion_share_bp,
    merge_small_directions,
)


def test_max_remainder_splits_exactly_ten_thousand():
    shares = apportion_share_bp([3, 3, 4])
    assert shares == [3000, 3000, 4000]
    assert sum(shares) == 10000


def test_tie_goes_to_earlier_position():
    shares = apportion_share_bp([1, 1, 1])
    assert shares == [3334, 3333, 3333]
    assert sum(shares) == 10000


def test_tie_goes_to_smallest_industry_code():
    snapshot_id = uuid.uuid4()
    items = [
        IndustrySnapshotItem(
            snapshot_id=snapshot_id,
            industry_code=code,
            industry_name=f"方向{code}",
            member_company_count=1,
            is_merged=False,
        )
        for code in ("A01", "B02", "C03")
    ]
    payload = to_items_payload(items)
    assert [row["industry_code"] for row in payload] == ["A01", "B02", "C03"]
    assert [row["share_bp"] for row in payload] == [3334, 3333, 3333]


def test_zero_total_yields_zero_shares():
    assert apportion_share_bp([0, 0]) == [0, 0]
    assert share_bp_values([0, 0]) == [0, 0]


def test_share_is_always_share_of_item_sum():
    # share_bp 的定义就是「占明细合计的万分比」，不接受与明细不一致的分母。
    assert share_bp_values([6, 4]) == [6000, 4000]
    assert sum(share_bp_values([6, 4])) == 10000


def test_merged_bucket_keeps_total_and_shares():
    catalog = (
        ("C35", "装备制造", 48),
        ("I65", "软件与信息服务", 30),
        ("M73", "研发设计", 9),
        ("F51", "批发贸易", 6),
        ("L72", "商务服务", 5),
        ("R90", "文化创意", 4),
        ("G54", "仓储物流", 3),
        ("E50", "建筑安装", 2),
    )
    rows = [
        DirectionCount(industry_code=code, industry_name=name, member_company_count=count)
        for code, name, count in catalog
    ]
    merged = merge_small_directions(rows)
    counts = [row.member_company_count for row in merged]
    assert MERGE_THRESHOLD == 5
    assert sum(counts) == 107
    assert merged[-1].industry_code == OTHER_CODE
    assert merged[-1].member_company_count == 9
    assert merged[-1].is_merged is True
    assert min(row.member_company_count for row in merged[:-1]) >= MERGE_THRESHOLD
    shares = share_bp_values(counts)
    assert sum(shares) == 10000
