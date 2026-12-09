"""AC2：响应 JSON 里没有企业名称或企业 ID 键，也没有任何企业级下钻入口。"""

from __future__ import annotations

import re
from datetime import date, datetime, timezone

import pytest

from app.models import Base
from tests.factories import make_snapshot

LATEST_URL = "/api/site/industry-stats"
HISTORY_URL = "/api/site/industry-stats/history"
UTC = timezone.utc

ENVELOPE_KEYS = {"code", "message", "data"}
LATEST_DATA_KEYS = {"snapshot_date", "total_member_companies", "items", "methodology"}
POINT_KEYS = {"month", "snapshot_date", "total_member_companies", "items"}
ITEM_KEYS = {"industry_code", "industry_name", "member_company_count", "share_bp", "is_merged"}

# 企业级字段的命名特征：company_name / company_id / enterprise_id / member_id ...
FORBIDDEN_KEY = re.compile(r"(company|enterprise|member|corp|firm)_?(id|name|uuid|code)$", re.I)
UUID_VALUE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I)
CREDIT_CODE = re.compile(r"\b[0-9A-Z]{18}\b")


def walk_keys(node, path="data"):
    """递归产出 (路径, 键名)。"""
    if isinstance(node, dict):
        for key, value in node.items():
            yield f"{path}.{key}", key
            yield from walk_keys(value, f"{path}.{key}")
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from walk_keys(value, f"{path}[{index}]")


@pytest.fixture()
def published_dataset(client, session):
    make_snapshot(session, snapshot_date=date(2026, 10, 31), counts=(40, 20, 8, 3))
    make_snapshot(session, snapshot_date=date(2026, 11, 30), counts=(42, 31, 14, 9, 5, 3, 2, 1))
    return client


def test_latest_response_has_only_whitelisted_keys(published_dataset):
    body = published_dataset.get(LATEST_URL).json()
    assert set(body) == ENVELOPE_KEYS
    assert set(body["data"]) == LATEST_DATA_KEYS
    for item in body["data"]["items"]:
        assert set(item) == ITEM_KEYS


def test_history_response_has_only_whitelisted_keys(published_dataset):
    body = published_dataset.get(HISTORY_URL, params={"months": 12}).json()
    assert set(body) == ENVELOPE_KEYS
    assert body["data"], "需要至少一个月份点"
    for point in body["data"]:
        assert set(point) == POINT_KEYS
        for item in point["items"]:
            assert set(item) == ITEM_KEYS


def test_no_key_smells_like_a_company_field(published_dataset):
    payloads = [
        published_dataset.get(LATEST_URL).json(),
        published_dataset.get(HISTORY_URL, params={"months": 12}).json(),
    ]
    for payload in payloads:
        for path, key in walk_keys(payload):
            assert not FORBIDDEN_KEY.search(key), f"{path} 命中企业级字段特征"


def test_no_uuid_or_credit_code_value_in_responses(published_dataset):
    text = published_dataset.get(LATEST_URL).text + published_dataset.get(
        HISTORY_URL, params={"months": 12}
    ).text
    assert not UUID_VALUE.search(text), "响应里出现了 UUID 形态的值，等价于泄漏企业/记录标识"
    assert not CREDIT_CODE.search(text), "响应里出现了统一社会信用代码形态的值"


@pytest.mark.parametrize(
    "param", ["company_id", "company_name", "enterprise_id", "member_id", "company"]
)
def test_drilldown_query_parameters_do_not_change_result(published_dataset, param):
    baseline = published_dataset.get(LATEST_URL)
    response = published_dataset.get(LATEST_URL, params={param: "x"})
    assert response.status_code == 200, response.text
    assert response.json() == baseline.json()


def test_drilldown_parameter_ignored_on_history(published_dataset):
    baseline = published_dataset.get(HISTORY_URL, params={"months": 12})
    response = published_dataset.get(
        HISTORY_URL, params={"months": 12, "company_id": "3"}
    )
    assert response.status_code == 200, response.text
    assert response.json() == baseline.json()


def test_unknown_pagination_parameters_are_ignored(published_dataset):
    baseline = published_dataset.get(LATEST_URL)
    response = published_dataset.get(LATEST_URL, params={"page": 2, "size": 50})
    assert response.status_code == 200
    assert response.json() == baseline.json()


def test_schema_stores_no_company_level_table_or_column():
    assert set(Base.metadata.tables) == {"industry_snapshot", "industry_snapshot_item"}
    for table_name, table in Base.metadata.tables.items():
        assert "company" not in table_name
        assert "enterprise" not in table_name
        for column in table.columns:
            name = column.name.lower()
            assert name not in {"company_name", "company_id", "enterprise_name", "enterprise_id"}
            assert not name.endswith("_company_id")
            assert not name.endswith("_company_name")


def test_methodology_contains_no_company_identifier(published_dataset):
    data = published_dataset.get(LATEST_URL).json()["data"]
    assert not UUID_VALUE.search(data["methodology"])
    assert "企业名称" not in data["methodology"]
