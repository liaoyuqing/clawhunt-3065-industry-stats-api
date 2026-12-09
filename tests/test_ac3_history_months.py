"""AC3：months=12 最多 12 个月份点；months 越界（如 30）返回 422。"""

from __future__ import annotations

from datetime import date, datetime, timezone

import pytest

from tests.factories import make_snapshot, monthly_snapshots

HISTORY_URL = "/api/site/industry-stats/history"
UTC = timezone.utc


def get_history(client, months=None):
    params = {} if months is None else {"months": months}
    response = client.get(HISTORY_URL, params=params)
    return response


def test_twelve_months_returns_exactly_twelve_points(client, session):
    monthly_snapshots(session, months=18)
    response = get_history(client, 12)
    assert response.status_code == 200
    body = response.json()
    assert body["code"] == 0
    points = body["data"]
    assert len(points) == 12
    months = [point["month"] for point in points]
    assert len(set(months)) == 12
    assert months == sorted(months)
    assert months[-1] == "2026-11"
    assert months[0] == "2025-12"


def test_twenty_four_months_returns_everything_available(client, session):
    monthly_snapshots(session, months=18)
    body = get_history(client, 24).json()
    assert len(body["data"]) == 18
    assert body["data"][0]["month"] == "2025-06"


def test_months_one_returns_single_latest_point(client, session):
    monthly_snapshots(session, months=5)
    body = get_history(client, 1).json()
    assert [point["month"] for point in body["data"]] == ["2026-11"]


def test_default_months_is_twelve(client, session):
    monthly_snapshots(session, months=18)
    body = get_history(client).json()
    assert len(body["data"]) == 12


@pytest.mark.parametrize("months", [30, 25, 0, -1, 100])
def test_out_of_range_months_returns_422(client, session, months):
    monthly_snapshots(session, months=3)
    response = get_history(client, months)
    assert response.status_code == 422, response.text
    body = response.json()
    assert body["code"] == 422
    assert body["data"] is None
    assert "months" in body["message"]


@pytest.mark.parametrize("months", ["abc", "12.5", ""])
def test_non_integer_months_returns_422(client, session, months):
    monthly_snapshots(session, months=3)
    response = get_history(client, months)
    assert response.status_code == 422


def test_boundary_values_are_accepted(client, session):
    monthly_snapshots(session, months=25)
    assert get_history(client, 1).status_code == 200
    assert get_history(client, 24).status_code == 200


def test_missing_month_is_not_fabricated(client, session):
    make_snapshot(session, snapshot_date=date(2026, 8, 28), counts=(30, 10, 6))
    make_snapshot(session, snapshot_date=date(2026, 10, 28), counts=(31, 10, 6))
    make_snapshot(session, snapshot_date=date(2026, 11, 28), counts=(32, 10, 6))
    points = get_history(client, 4).json()["data"]
    assert [point["month"] for point in points] == ["2026-08", "2026-10", "2026-11"]


def test_same_month_keeps_the_last_published_snapshot(client, session):
    make_snapshot(
        session,
        snapshot_date=date(2026, 11, 10),
        counts=(10, 6),
        created_at=datetime(2026, 11, 10, 8, 0, tzinfo=UTC),
    )
    make_snapshot(
        session,
        snapshot_date=date(2026, 11, 28),
        counts=(20, 6),
        created_at=datetime(2026, 11, 28, 8, 0, tzinfo=UTC),
    )
    points = get_history(client, 1).json()["data"]
    assert len(points) == 1
    assert points[0]["snapshot_date"] == "2026-11-28"
    assert points[0]["total_member_companies"] == 26


def test_unpublished_snapshot_is_not_a_history_point(client, session):
    make_snapshot(session, snapshot_date=date(2026, 10, 30), counts=(10, 6))
    make_snapshot(session, snapshot_date=date(2026, 11, 30), counts=(99, 6), published=False)
    points = get_history(client, 3).json()["data"]
    assert [point["month"] for point in points] == ["2026-10"]


def test_soft_deleted_snapshot_is_not_a_history_point(client, session):
    make_snapshot(
        session,
        snapshot_date=date(2026, 10, 30),
        counts=(10, 6),
        deleted_at=datetime(2026, 10, 31, 8, 0, tzinfo=UTC),
    )
    make_snapshot(session, snapshot_date=date(2026, 11, 30), counts=(12, 6))
    points = get_history(client, 3).json()["data"]
    assert [point["month"] for point in points] == ["2026-11"]


def test_older_than_window_is_excluded(client, session):
    monthly_snapshots(session, months=6)
    points = get_history(client, 3).json()["data"]
    assert [point["month"] for point in points] == ["2026-09", "2026-10", "2026-11"]


def test_point_carries_counts_and_share(client, session):
    make_snapshot(session, snapshot_date=date(2026, 11, 30))
    point = get_history(client, 1).json()["data"][0]
    assert point["total_member_companies"] == 107
    assert sum(item["member_company_count"] for item in point["items"]) == 107
    assert sum(item["share_bp"] for item in point["items"]) == 10000
