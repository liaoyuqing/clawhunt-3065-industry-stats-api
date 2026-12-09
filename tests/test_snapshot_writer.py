"""写入路径：合并只发生一次，库里只有合并后的方向；软删除与未发布不入读接口。"""

from __future__ import annotations

import uuid
from datetime import date, datetime, timezone

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.models import IndustrySnapshot, IndustrySnapshotItem
from app.services.merging import OTHER_CODE, DirectionCount, MergeError
from app.services.snapshot_writer import DEFAULT_METHODOLOGY, SnapshotWriteError, build_snapshot
from tests.conftest import ORG_ID, SITE_ID
from tests.factories import make_snapshot

UTC = timezone.utc


def test_only_merged_directions_are_persisted(session):
    make_snapshot(session, snapshot_date=date(2026, 11, 30))
    stored = session.scalars(select(IndustrySnapshotItem)).all()
    assert len(stored) == 6
    assert [item.industry_code for item in stored if item.is_merged] == [OTHER_CODE]
    assert all(item.member_company_count >= 5 for item in stored if not item.is_merged)


def test_total_member_companies_is_sum_of_raw_counts(session):
    snapshot = make_snapshot(session, snapshot_date=date(2026, 11, 30))
    stored_total = sum(item.member_company_count for item in snapshot.items)
    assert snapshot.total_member_companies == 107
    assert stored_total == 107


def test_unified_business_columns_are_filled(session):
    snapshot = make_snapshot(session, snapshot_date=date(2026, 11, 30))
    assert snapshot.id and isinstance(snapshot.id, uuid.UUID)
    assert snapshot.org_id == ORG_ID
    assert snapshot.site_id == SITE_ID
    assert snapshot.created_at is not None
    assert snapshot.updated_at is not None
    assert snapshot.deleted_at is None
    assert all(item.org_id == ORG_ID and item.site_id == SITE_ID for item in snapshot.items)


def test_methodology_default_and_override(session):
    snapshot = make_snapshot(session, snapshot_date=date(2026, 11, 30))
    assert snapshot.methodology == DEFAULT_METHODOLOGY
    custom = "统计对象为在籍会员企业；每周更新；少于 5 家的方向合并为其他。"
    other = make_snapshot(session, snapshot_date=date(2026, 11, 29), methodology=custom)
    assert other.methodology == custom


def test_empty_methodology_is_rejected(session):
    with pytest.raises(SnapshotWriteError):
        build_snapshot(
            session,
            org_id=ORG_ID,
            site_id=SITE_ID,
            snapshot_date=date(2026, 11, 30),
            directions=[DirectionCount("C35", "装备制造", 6)],
            methodology="   ",
        )


def test_negative_direction_count_is_rejected(session):
    with pytest.raises(MergeError):
        build_snapshot(
            session,
            org_id=ORG_ID,
            site_id=SITE_ID,
            snapshot_date=date(2026, 11, 30),
            directions=[DirectionCount("C35", "装备制造", -1)],
        )


def test_duplicate_direction_code_hits_unique_constraint(session):
    snapshot = build_snapshot(
        session,
        org_id=ORG_ID,
        site_id=SITE_ID,
        snapshot_date=date(2026, 11, 30),
        directions=[DirectionCount("C35", "装备制造", 6)],
    )
    session.commit()
    duplicate = IndustrySnapshotItem(
        org_id=ORG_ID,
        site_id=SITE_ID,
        snapshot_id=snapshot.id,
        industry_code="C35",
        industry_name="装备制造",
        member_company_count=7,
        is_merged=False,
    )
    session.add(duplicate)
    with pytest.raises(IntegrityError):
        session.flush()
    session.rollback()


def test_empty_direction_list_is_allowed(session, client):
    make_snapshot(session, snapshot_date=date(2026, 11, 30), counts=())
    data = client.get("/api/site/industry-stats").json()["data"]
    assert data["total_member_companies"] == 0
    assert data["items"] == []


def test_two_snapshots_on_the_same_day_are_both_kept(session):
    make_snapshot(
        session,
        snapshot_date=date(2026, 11, 30),
        counts=(10, 6),
        created_at=datetime(2026, 11, 30, 7, 0, tzinfo=UTC),
    )
    make_snapshot(
        session,
        snapshot_date=date(2026, 11, 30),
        counts=(12, 6),
        created_at=datetime(2026, 11, 30, 18, 0, tzinfo=UTC),
    )
    assert len(session.scalars(select(IndustrySnapshot)).all()) == 2


def test_soft_deleted_snapshot_disappears_from_latest(client, session):
    make_snapshot(session, snapshot_date=date(2026, 10, 31), counts=(10, 6))
    latest = make_snapshot(session, snapshot_date=date(2026, 11, 30), counts=(12, 6))
    latest.deleted_at = datetime(2026, 11, 30, 23, 0, tzinfo=UTC)
    session.commit()
    body = client.get("/api/site/industry-stats").json()
    assert body["data"]["snapshot_date"] == "2026-10-31"
