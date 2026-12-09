"""逐条打印验收证据：真实数据库 + 真实应用对象，现跑现算，不引用测试用例里的常量。

输出为一行一项的机器可读格式：AC | case | expected | actual | result | evidence。
"""

from __future__ import annotations

import re
import sys
from contextlib import contextmanager
import uuid
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.db import get_session  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import Base, IndustrySnapshot, IndustrySnapshotItem  # noqa: E402
from app.services.merging import DirectionCount  # noqa: E402
from app.services.snapshot_writer import build_snapshot  # noqa: E402
from scripts._db import build_engine, database_url, db_banner  # noqa: E402

ORG_ID = uuid.UUID("11111111-1111-4111-8111-111111111111")
SITE_ID = uuid.UUID("22222222-2222-4222-8222-222222222222")
CATALOG = [
    ("C35", "装备制造"),
    ("I65", "软件与信息服务"),
    ("M73", "研发设计"),
    ("F51", "批发贸易"),
    ("L72", "商务服务"),
    ("R90", "文化创意"),
    ("G54", "仓储物流"),
    ("E50", "建筑安装"),
]
FORBIDDEN_KEY = re.compile(r"^(company|enterprise|member|corp|firm)_(id|name|uuid|code|key)$", re.I)
FORBIDDEN_VALUE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$|^[0-9A-Z]{18}$")

rows: list[tuple[str, str, str, str, bool, str]] = []


def record(ac: str, case: str, expected: str, actual: str, ok: bool, evidence: str) -> None:
    rows.append((ac, case, expected, actual, ok, evidence))


def walk_keys(node) -> list[str]:
    found: list[str] = []
    if isinstance(node, dict):
        for key, value in node.items():
            found.append(str(key))
            found.extend(walk_keys(value))
    elif isinstance(node, list):
        for item in node:
            found.extend(walk_keys(item))
    return found


def walk_values(node) -> list[str]:
    found: list[str] = []
    if isinstance(node, dict):
        for value in node.values():
            found.extend(walk_values(value))
    elif isinstance(node, list):
        for item in node:
            found.extend(walk_values(item))
    elif isinstance(node, str):
        found.append(node)
    return found


def directions(counts: list[int], start: int = 0) -> list[DirectionCount]:
    return [
        DirectionCount(code, name, counts[start + index])
        for index, (code, name) in enumerate(CATALOG[: len(counts)])
    ]


def seed(session, snapshot_date: date, counts: list[int], published: bool = True):
    return build_snapshot(
        session,
        org_id=ORG_ID,
        site_id=SITE_ID,
        snapshot_date=snapshot_date,
        directions=directions(counts),
        published=published,
    )


def main() -> int:
    engine = build_engine(database_url())
    factory = sessionmaker(bind=engine, expire_on_commit=False, future=True)
    print(db_banner(engine))

    def reset() -> None:
        Base.metadata.drop_all(engine)
        Base.metadata.create_all(engine)

    @contextmanager
    def client_for(app):
        def override():
            session = factory()
            try:
                yield session
            finally:
                session.close()

        app.dependency_overrides[get_session] = override
        with TestClient(app) as client:
            try:
                yield client
            finally:
                app.dependency_overrides.clear()

    app = create_app()

    # ---------- AC1：没有已发布快照时 data 必为 null ----------
    reset()
    with client_for(app) as client:
        response = client.get("/api/site/industry-stats")
        body = response.json()
        record(
            "AC1", "empty-database",
            "status=200 && data===null",
            f"status={response.status_code} data_is_null={body.get('data') is None}",
            response.status_code == 200 and body.get("data") is None,
            "GET /api/site/industry-stats",
        )

    reset()
    with factory() as session:
        seed(session, date(2026, 9, 30), [40, 25, 9, 7, 6, 3, 2, 1], published=False)
        seed(session, date(2026, 10, 31), [44, 27, 9, 7, 6, 3, 2, 1], published=False)
        seed(session, date(2026, 11, 30), [48, 30, 9, 7, 6, 3, 2, 1], published=False)
        session.commit()
    with client_for(app) as client:
        response = client.get("/api/site/industry-stats")
        body = response.json()
        record(
            "AC1", "only-unpublished",
            "status=200 && data===null",
            f"status={response.status_code} data_is_null={body.get('data') is None}",
            response.status_code == 200 and body.get("data") is None,
            "GET /api/site/industry-stats",
        )

    reset()
    with factory() as session:
        seed(session, date(2026, 10, 31), [44, 27, 9, 7, 6, 3, 2, 1], published=True)
        seed(session, date(2026, 11, 30), [48, 30, 9, 7, 6, 3, 2, 1], published=False)
        session.commit()
    with client_for(app) as client:
        response = client.get("/api/site/industry-stats")
        payload = response.json()["data"]
        record(
            "AC1", "newer-unpublished-ignored",
            "snapshot_date=2026-10-31",
            f"snapshot_date={payload['snapshot_date']} items={len(payload['items'])}",
            payload["snapshot_date"] == "2026-10-31",
            "GET /api/site/industry-stats",
        )

    reset()
    with factory() as session:
        snapshot = seed(session, date(2026, 10, 31), [44, 27, 9, 7, 6, 3, 2, 1], published=True)
        snapshot.deleted_at = snapshot.created_at
        session.commit()
    with client_for(app) as client:
        response = client.get("/api/site/industry-stats")
        record(
            "AC1", "soft-deleted-ignored",
            "data===null",
            f"status={response.status_code} data_is_null={response.json().get('data') is None}",
            response.json().get("data") is None,
            "GET /api/site/industry-stats",
        )

    # ---------- AC2：响应不含企业级名称/ID 键，下钻参数不改变结果 ----------
    reset()
    with factory() as session:
        seed(session, date(2026, 11, 30), [48, 30, 9, 6, 4, 3, 2, 1], published=True)
        session.commit()
    with client_for(app) as client:
        latest = client.get("/api/site/industry-stats")
        history = client.get("/api/site/industry-stats/history", params={"months": 12})
        payload = latest.json()
        keys = walk_keys(payload) + walk_keys(history.json())
        hits = sorted({key for key in keys if FORBIDDEN_KEY.search(key)})
        values = walk_values(payload) + walk_values(history.json())
        value_hits = sorted({value for value in values if FORBIDDEN_VALUE.match(value)})
        record(
            "AC2", "key-scan",
            "0 个企业级键",
            f"keys={len(keys)} forbidden_hits={len(hits)} hit_names={hits}",
            not hits,
            "GET /api/site/industry-stats + history?months=12",
        )
        record(
            "AC2", "value-scan",
            "0 个 UUID / 统一社会信用代码形态的值",
            f"values={len(values)} suspicious={len(value_hits)}",
            not value_hits,
            "GET /api/site/industry-stats + history?months=12",
        )
        bare = client.get("/api/site/industry-stats")
        if bare.status_code != 200:
            raise SystemExit(f"基线请求异常：status={bare.status_code}")
        drilldown = client.get("/api/site/industry-stats", params={"company_id": "7"})
        drilldown_body = drilldown.json()
        drilldown_ok = (
            drilldown.status_code == 422
            and drilldown_body.get("code") == 422
            and drilldown_body.get("data") is None
            and "企业维度" in str(drilldown_body.get("message", ""))
        )
        record(
            "AC2", "drilldown-param-rejected",
            "status=422，code=422，data 为 null，message 拒绝企业维度下钻",
            f"status={drilldown.status_code} code={drilldown_body.get('code')}"
            f" data_is_null={drilldown_body.get('data') is None}",
            drilldown_ok,
            "GET /api/site/industry-stats?company_id=7",
        )
        ignored = client.get("/api/site/industry-stats", params={"page_size": "100"})
        record(
            "AC2", "non-company-param-ignored",
            "status=200 且 data 与不带参数逐字一致",
            f"status={ignored.status_code} same_data={ignored.json() == bare.json()}",
            ignored.status_code == 200 and ignored.json() == bare.json(),
            "GET /api/site/industry-stats?page_size=100 对比不带参数",
        )
    from sqlalchemy import inspect as sa_inspect

    table_names = sorted(
        name for name in sa_inspect(engine).get_table_names() if name != "alembic_version"
    )
    column_hits = []
    for table in table_names:
        for column in sa_inspect(engine).get_columns(table):
            if re.search(r"(company|enterprise|member|corp|firm)_(id|name|uuid|code)", column["name"], re.I):
                column_hits.append(f"{table}.{column['name']}")
    record(
        "AC2", "schema-has-no-company-table",
        "只有 industry_snapshot / industry_snapshot_item，且无企业级列",
        f"tables={table_names} company_columns={column_hits}",
        table_names == ["industry_snapshot", "industry_snapshot_item"] and not column_hits,
        "information_schema via SQLAlchemy inspector",
    )

    # ---------- AC3：months 边界与月份点数量 ----------
    reset()
    with factory() as session:
        for offset in range(18):
            index = 2026 * 12 + 10 - offset
            year, month = index // 12, index % 12 + 1
            seed(session, date(year, month, 27), [40 + offset, 20 + offset, 9, 7, 6, 3, 2, 1])
        session.commit()
    with client_for(app) as client:
        twelve = client.get("/api/site/industry-stats/history", params={"months": 12})
        points = twelve.json()["data"]
        record(
            "AC3", "months=12",
            "status=200 && len(points)<=12",
            f"status={twelve.status_code} points={len(points)}",
            twelve.status_code == 200 and len(points) <= 12,
            "GET /api/site/industry-stats/history?months=12",
        )
        thirty = client.get("/api/site/industry-stats/history", params={"months": 30})
        record(
            "AC3", "months=30",
            "status=422",
            f"status={thirty.status_code} code={thirty.json().get('code')}",
            thirty.status_code == 422,
            "GET /api/site/industry-stats/history?months=30",
        )
        for value in (1, 24):
            response = client.get("/api/site/industry-stats/history", params={"months": value})
            count = len(response.json()["data"])
            record(
                "AC3", f"months={value}",
                f"status=200 && 1<=points<={value}",
                f"status={response.status_code} points={count}",
                response.status_code == 200 and 1 <= count <= value,
                f"GET /api/site/industry-stats/history?months={value}",
            )
        default = client.get("/api/site/industry-stats/history")
        record(
            "AC3", "months-omitted",
            "默认 12 个月窗口",
            f"points={len(default.json()['data'])}",
            len(default.json()["data"]) == 12,
            "GET /api/site/industry-stats/history",
        )

    # ---------- 合并口径与份额 ----------
    reset()
    with factory() as session:
        seed(session, date(2026, 11, 30), [48, 30, 9, 6, 5, 4, 3, 2], published=True)
        session.commit()
    with client_for(app) as client:
        payload = client.get("/api/site/industry-stats").json()["data"]
        items = payload["items"]
        merged = [item for item in items if item["is_merged"]]
        small_raw = 4 + 3 + 2
        record(
            "MERGE", "small-directions-merged",
            "6 个方向（5 个大方向 + OTHER=9）",
            f"items={len(items)} merged={len(merged)} other_count={merged[0]['member_company_count'] if merged else None}",
            len(items) == 6 and len(merged) == 1 and merged[0]["member_company_count"] == small_raw,
            "GET /api/site/industry-stats",
        )
        total = sum(item["member_company_count"] for item in items)
        record(
            "MERGE", "total-conserved",
            "并入前后企业总数不变 = 107",
            f"total={total} payload_total={payload['total_member_companies']}",
            total == 107 == payload["total_member_companies"],
            "GET /api/site/industry-stats",
        )
        share = sum(item["share_bp"] for item in items)
        record(
            "SHARE", "share-sum",
            "share_bp 合计 = 10000",
            f"share_sum={share} max={max(item['share_bp'] for item in items)}",
            share == 10000,
            "GET /api/site/industry-stats",
        )
        record(
            "MERGE", "no-small-direction-exposed",
            "非合并项计数全部 >= 5",
            f"min_unmerged={min(item['member_company_count'] for item in items if not item['is_merged'])}",
            min(item["member_company_count"] for item in items if not item["is_merged"]) >= 5,
            "GET /api/site/industry-stats",
        )

    # ---------- history 取每月最后一份已发布快照 ----------
    reset()
    with factory() as session:
        seed(session, date(2026, 9, 5), [10, 8, 9, 7, 6, 3, 2, 1])
        seed(session, date(2026, 9, 26), [20, 18, 9, 7, 6, 3, 2, 1])
        seed(session, date(2026, 10, 27), [30, 28, 9, 7, 6, 3, 2, 1])
        seed(session, date(2026, 11, 27), [40, 38, 9, 7, 6, 3, 2, 1], published=False)
        session.commit()
    with client_for(app) as client:
        points = client.get("/api/site/industry-stats/history", params={"months": 12}).json()["data"]
        months = [point["month"] for point in points]
        september = next(point for point in points if point["month"] == "2026-09")
        sept_total = sum(item["member_company_count"] for item in september["items"])
        record(
            "HISTORY", "last-published-of-month",
            "2026-09 取 09-26 那份（合计 66）",
            f"sept_total={sept_total} points={len(points)} months={months}",
            sept_total == 66 and "2026-11" not in months,
            "GET /api/site/industry-stats/history?months=12",
        )

    app.dependency_overrides.clear()
    engine.dispose()

    failures = 0
    for ac_name, case, expected, actual, ok, evidence in rows:
        failures += 0 if ok else 1
        print(
            f"AC={ac_name} | case={case} | expected={expected} | actual={actual} "
            f"| result={'PASS' if ok else 'FAIL'} | evidence={evidence}"
        )
    print(f"cases={len(rows)} failures={failures}")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())