"""AC1：没有已发布快照时 data=null；有已发布快照时只返回最新的那份。"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from tests.factories import make_snapshot

LATEST_URL = "/api/site/industry-stats"
HISTORY_URL = "/api/site/industry-stats/history"
UTC = timezone.utc


def fetch(client) -> dict:
    response = client.get(LATEST_URL)
    assert response.status_code == 200, response.text
    return response.json()


def test_empty_database_returns_null(client):
    body = fetch(client)
    assert body["code"] == 0
    assert body["message"] == "ok"
    assert body["data"] is None


def test_only_unpublished_snapshot_returns_null(client, session):
    make_snapshot(session, snapshot_date=date(2026, 11, 30), published=False)
    assert fetch(client)["data"] is None


def test_several_unpublished_snapshots_return_null(client, session):
    for day in (5, 12, 19, 26):
        make_snapshot(session, snapshot_date=date(2026, 11, day), published=False)
    assert fetch(client)["data"] is None


def test_unpublished_snapshot_newer_than_published_is_ignored(client, session):
    make_snapshot(session, snapshot_date=date(2026, 10, 31), published=True, counts=(20, 10, 6))
    make_snapshot(session, snapshot_date=date(2026, 11, 30), published=False, counts=(30, 10, 6))
    body = fetch(client)
    assert body["data"]["snapshot_date"] == "2026-10-31"
    assert body["data"]["total_member_companies"] == 36


def test_soft_deleted_published_snapshot_returns_null(client, session):
    make_snapshot(
        session,
        snapshot_date=date(2026, 11, 30),
        published=True,
        deleted_at=datetime(2026, 11, 30, 23, 0, tzinfo=UTC),
    )
    assert fetch(client)["data"] is None


def test_deleted_snapshot_same_day_as_published_is_ignored(client, session):
    make_snapshot(session, snapshot_date=date(2026, 11, 30), counts=(10, 6))
    make_snapshot(
        session,
        snapshot_date=date(2026, 11, 30),
        counts=(99, 99),
        created_at=datetime(2026, 11, 30, 23, 30, tzinfo=UTC),
        deleted_at=datetime(2026, 12, 1, 0, 5, tzinfo=UTC),
    )
    body = fetch(client)
    assert body["data"]["snapshot_date"] == "2026-11-30"
    assert body["data"]["total_member_companies"] == 16
    assert [item["member_company_count"] for item in body["data"]["items"]] == [10, 6]


def test_latest_published_snapshot_wins(client, session):
    make_snapshot(session, snapshot_date=date(2026, 9, 30), counts=(11, 7, 6))
    make_snapshot(session, snapshot_date=date(2026, 11, 30), counts=(21, 17, 6))
    make_snapshot(session, snapshot_date=date(2026, 10, 31), counts=(15, 12, 6))
    body = fetch(client)
    assert body["data"]["snapshot_date"] == "2026-11-30"
    assert body["data"]["total_member_companies"] == 44


def test_same_snapshot_date_uses_later_created_at(client, session):
    make_snapshot(
        session,
        snapshot_date=date(2026, 11, 30),
        counts=(10, 6),
        created_at=datetime(2026, 11, 30, 8, 0, tzinfo=UTC),
    )
    make_snapshot(
        session,
        snapshot_date=date(2026, 11, 30),
        counts=(12, 7),
        created_at=datetime(2026, 11, 30, 9, 30, tzinfo=UTC),
    )
    body = fetch(client)
    assert body["data"]["total_member_companies"] == 19
    assert [item["member_company_count"] for item in body["data"]["items"]] == [12, 7]


def test_payload_has_contract_fields(client, session):
    make_snapshot(session, snapshot_date=date(2026, 11, 30))
    data = fetch(client)["data"]
    assert set(data) == {"snapshot_date", "total_member_companies", "items", "methodology"}
    assert data["total_member_companies"] == 107
    assert "在籍会员企业" in data["methodology"]
    assert "每日更新" in data["methodology"]
    assert "少于 5 家" in data["methodology"]
    assert set(data["items"][0]) == {
        "industry_code",
        "industry_name",
        "member_company_count",
        "share_bp",
        "is_merged",
    }


def test_items_are_sorted_by_count_desc(client, session):
    make_snapshot(session, snapshot_date=date(2026, 11, 30))
    counts = [item["member_company_count"] for item in fetch(client)["data"]["items"]]
    assert counts == sorted(counts, reverse=True)


def test_history_is_empty_list_when_nothing_published(client, session):
    make_snapshot(session, snapshot_date=date(2026, 11, 30), published=False)
    body = client.get(HISTORY_URL, params={"months": 12}).json()
    assert body["code"] == 0
    assert body["data"] == []


def test_snapshot_date_is_iso_formatted(client, session):
    make_snapshot(session, snapshot_date=date(2026, 1, 5), counts=(9, 6))
    assert fetch(client)["data"]["snapshot_date"] == "2026-01-05"
