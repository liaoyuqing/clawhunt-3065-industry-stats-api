"""合并口径：少于 5 家的方向并入「其他」，合计不丢、原始小方向不落库。"""

from __future__ import annotations

from datetime import date

import pytest

from app.services.merging import (
    MERGE_THRESHOLD,
    OTHER_CODE,
    OTHER_NAME,
    DirectionCount,
    MergeError,
    merge_small_directions,
)
from tests.factories import make_snapshot


def rows(*counts: int) -> list[DirectionCount]:
    return [
        DirectionCount(industry_code=f"D{index}", industry_name=f"方向{index}", member_company_count=count)
        for index, count in enumerate(counts)
    ]


def test_threshold_is_five():
    assert MERGE_THRESHOLD == 5


def test_small_directions_merge_into_other():
    merged = merge_small_directions(rows(9, 7, 3, 2, 1))
    assert [(item.industry_code, item.member_company_count, item.is_merged) for item in merged] == [
        ("D0", 9, False),
        ("D1", 7, False),
        (OTHER_CODE, 6, True),
    ]
    assert merged[-1].industry_name == OTHER_NAME


def test_exactly_threshold_is_kept_separately():
    merged = merge_small_directions(rows(5, 4))
    assert [item.industry_code for item in merged] == ["D0", OTHER_CODE]
    assert merged[1].member_company_count == 4


def test_all_below_threshold_collapses_to_one_other():
    merged = merge_small_directions(rows(4, 3, 2, 1))
    assert len(merged) == 1
    assert merged[0].industry_code == OTHER_CODE
    assert merged[0].member_company_count == 10
    assert merged[0].is_merged is True


def test_no_small_direction_means_no_other():
    merged = merge_small_directions(rows(9, 5, 31))
    assert OTHER_CODE not in {item.industry_code for item in merged}
    assert len(merged) == 3


def test_zero_count_direction_is_merged():
    merged = merge_small_directions(rows(9, 0))
    assert merged[-1].industry_code == OTHER_CODE
    assert merged[-1].member_company_count == 0


def test_total_is_preserved_by_merging():
    merged = merge_small_directions(rows(42, 31, 14, 9, 5, 3, 2, 1))
    assert sum(item.member_company_count for item in merged) == 107


def test_custom_threshold():
    merged = merge_small_directions(rows(12, 9, 3), threshold=10)
    assert [item.industry_code for item in merged] == ["D0", OTHER_CODE]
    assert merged[-1].member_company_count == 12


def test_threshold_below_one_is_rejected():
    with pytest.raises(MergeError):
        merge_small_directions(rows(5), threshold=0)


def test_reserved_other_code_is_rejected():
    with pytest.raises(MergeError):
        merge_small_directions(
            [DirectionCount(industry_code=OTHER_CODE, industry_name="其他", member_company_count=3)]
        )


def test_duplicate_codes_are_rejected():
    with pytest.raises(MergeError):
        merge_small_directions(
            [
                DirectionCount(industry_code="D0", industry_name="甲", member_company_count=6),
                DirectionCount(industry_code="D0", industry_name="甲", member_company_count=7),
            ]
        )


def test_negative_count_is_rejected():
    with pytest.raises(MergeError):
        merge_small_directions(rows(6, -1))


def test_empty_input_produces_no_direction():
    assert merge_small_directions([]) == []


def test_api_never_exposes_a_direction_below_threshold(client, session):
    make_snapshot(session, snapshot_date=date(2026, 11, 30))
    items = client.get("/api/site/industry-stats").json()["data"]["items"]
    codes = {item["industry_code"] for item in items}
    assert {"C35", "I65", "M73", "F51", "L72", OTHER_CODE} == codes
    assert [item for item in items if item["is_merged"]] == [
        {"industry_code": OTHER_CODE, "industry_name": OTHER_NAME,
         "member_company_count": 6, "share_bp": 561, "is_merged": True}
    ]
    assert all(item["member_company_count"] >= MERGE_THRESHOLD for item in items if not item["is_merged"])
    assert sum(item["member_company_count"] for item in items) == 107
