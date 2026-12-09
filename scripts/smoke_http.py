"""通过 ASGI 传输层对两个接口发真实请求，断言状态码与响应体，输出可机器核对的冒烟日志。

不监听端口、不依赖主机地址：请求仍然经过路由、依赖注入、参数校验与序列化全链路。
"""

from __future__ import annotations

import sys
import uuid
from contextlib import contextmanager
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import update  # noqa: E402
from sqlalchemy.orm import Session, sessionmaker  # noqa: E402

from app.db import get_session  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import Base, IndustrySnapshot  # noqa: E402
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
]
LINE = "-" * 72


def seed(session: Session) -> None:
    for offset in range(14):
        index = 2026 * 12 + 10 - offset
        year, month = index // 12, index % 12 + 1
        counts = [40 + offset, 20 + offset, 9, 7, 6, 3, 2]
        build_snapshot(
            session,
            org_id=ORG_ID,
            site_id=SITE_ID,
            snapshot_date=date(year, month, 27),
            directions=[
                DirectionCount(code, name, count)
                for (code, name), count in zip(CATALOG, counts)
            ],
            published=True,
        )
    session.commit()


@contextmanager
def asgi_client(app, factory):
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


def main() -> int:
    engine = build_engine(database_url())
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False, future=True)
    with factory() as session:
        seed(session)

    app = create_app()
    requests = [
        ("latest", "GET", "/api/site/industry-stats", None, 200),
        ("latest-null", "GET", "/api/site/industry-stats", None, 200),
        ("history-12", "GET", "/api/site/industry-stats/history", {"months": 12}, 200),
        ("history-30", "GET", "/api/site/industry-stats/history", {"months": 30}, 422),
        ("history-non-int", "GET", "/api/site/industry-stats/history", {"months": "abc"}, 422),
        ("drilldown-rejected", "GET", "/api/site/industry-stats", {"company_id": "7"}, 422),
        ("unknown-param-ignored", "GET", "/api/site/industry-stats", {"page_size": "100"}, 200),
        ("write-method", "POST", "/api/site/industry-stats", None, 405),
    ]

    failures = 0
    print(db_banner(engine))
    with asgi_client(app, factory) as client:
        for name, method, path, params, expected in requests:
            if name == "latest-null":
                with factory() as session:
                    session.execute(update(IndustrySnapshot).values(published=False))
                    session.commit()
                response = client.request(method, path, params=params)
                with factory() as session:
                    session.execute(update(IndustrySnapshot).values(published=True))
                    session.commit()
            else:
                response = client.request(method, path, params=params)

            print(LINE)
            print(f"case={name} request={method} {path} params={params or {}}")
            print(f"status={response.status_code} expected={expected}")
            print(f"body={response.text[:400]}")
            ok = response.status_code == expected
            if name == "latest" and ok:
                payload = response.json()["data"]
                share_sum = sum(item["share_bp"] for item in payload["items"])
                ok = (
                    payload["snapshot_date"] == "2026-11-27"
                    and len(payload["items"]) == 6
                    and share_sum == 10000
                )
                print(
                    "latest_snapshot_date=" + payload["snapshot_date"]
                    + " items=" + str(len(payload["items"]))
                    + " total=" + str(payload["total_member_companies"])
                    + " share_sum=" + str(share_sum)
                )
            if name == "latest-null" and ok:
                ok = response.json()["data"] is None
                print("data_is_null=" + str(response.json()["data"] is None))
            if name == "history-12" and ok:
                points = response.json()["data"]
                ok = len(points) == 12
                print(
                    "points=" + str(len(points))
                    + " first=" + points[0]["month"]
                    + " last=" + points[-1]["month"]
                )
            if name == "history-30" and ok:
                ok = response.json().get("code") == 422
                print("error_code=" + str(response.json().get("code")))
            if name == "drilldown-rejected" and ok:
                body = response.json()
                ok = body.get("code") == 422 and body.get("data") is None
                print("error_code=" + str(body.get("code"))
                      + " data_is_null=" + str(body.get("data") is None))
            if name == "unknown-param-ignored" and ok:
                print("data_keys=" + ",".join(sorted(response.json()["data"])))
            print(f"result={'PASS' if ok else 'FAIL'}")
            failures += 0 if ok else 1

    Base.metadata.drop_all(engine)
    engine.dispose()
    print(LINE)
    print(f"cases={len(requests)} failures={failures}")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())