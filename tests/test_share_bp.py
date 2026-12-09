"""份额换算：万分比整数，合计恰好 10000，最大余数法确定可复现。"""

from __future__ import annotations

from datetime import date

import pytest

from app.services.industry_stats import share_bp_values
from app.services.merging import apportion_share_bp
from tests.factories import make_snapshot


def test_shares_sum_to_full_basis():
    shares = apportion_share_bp([42, 31, 14, 9, 5, 3, 2, 1])
    assert sum(shares) == 10000
    assert all(isinstance(value, int) for value in shares)


def test_single_direction_takes_everything():
    assert apportion_share_bp([7]) == [10000]


def test_two_thirds_split_uses_largest_remainder():
    assert apportion_share_bp([1, 2]) == [3333, 6667]


def test_zero_total_returns_zeros():
    assert apportion_share_bp([0, 0, 0]) == [0, 0, 0]
    assert apportion_share_bp([]) == []


def test_negative_count_is_rejected():
    with pytest.raises(ValueError):
        apportion_share_bp([3, -1])


def test_non_positive_basis_is_rejected():
    with pytest.raises(ValueError):
        apportion_share_bp([3, 4], total_bp=0)


def test_result_is_deterministic():
    first = apportion_share_bp([13, 13, 13, 13])
    second = apportion_share_bp([13, 13, 13, 13])
    assert first == second == [2500, 2500, 2500, 2500]


def test_service_shares_item_sum_as_denominator():
    # 分母恒为明细之和（与快照 total_member_companies 相等），合计恰好 10000。
    assert share_bp_values([3, 3]) == [5000, 5000]
    assert sum(share_bp_values([9, 9])) == 10000


def test_service_all_zero_items_yield_zero_shares():
    assert share_bp_values([0, 0]) == [0, 0]


def test_api_shares_match_merged_counts(client, session):
    make_snapshot(session, snapshot_date=date(2026, 11, 30))
    items = client.get("/api/site/industry-stats").json()["data"]["items"]
    assert sum(item["share_bp"] for item in items) == 10000
    other = next(item for item in items if item["is_merged"])
    assert other["share_bp"] == round(6 * 10000 / 107)
