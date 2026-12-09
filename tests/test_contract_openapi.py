"""契约：路径、参数边界、字段集合与随仓库提交的 OpenAPI 文档一致。"""

from __future__ import annotations

import json
from pathlib import Path

from app.config import API_TITLE, API_VERSION
from app.main import app
from tests.factories import make_snapshot
from datetime import date

ROOT = Path(__file__).resolve().parents[1]
OPENAPI_FILE = ROOT / "docs" / "openapi.json"
LATEST = "/api/site/industry-stats"
HISTORY = "/api/site/industry-stats/history"


def openapi_doc() -> dict:
    return app.openapi()


def test_both_paths_are_published():
    paths = openapi_doc()["paths"]
    assert set(paths) == {LATEST, HISTORY}
    assert set(paths[LATEST]) == {"get"}
    assert set(paths[HISTORY]) == {"get"}


def test_months_parameter_bounds_are_documented():
    parameters = openapi_doc()["paths"][HISTORY]["get"]["parameters"]
    months = next(parameter for parameter in parameters if parameter["name"] == "months")
    assert months["in"] == "query"
    assert months["required"] is False
    assert months["schema"]["type"] == "integer"
    assert months["schema"]["minimum"] == 1
    assert months["schema"]["maximum"] == 24
    assert months["schema"]["default"] == 12


def test_latest_response_schema_fields():
    schemas = openapi_doc()["components"]["schemas"]
    latest = schemas["IndustrySnapshotData"]["properties"]
    assert set(latest) == {"snapshot_date", "total_member_companies", "items", "methodology"}
    item = schemas["IndustryItem"]["properties"]
    assert set(item) == {
        "industry_code",
        "industry_name",
        "member_company_count",
        "share_bp",
        "is_merged",
    }
    point = schemas["HistoryPoint"]["properties"]
    assert set(point) == {"month", "snapshot_date", "total_member_companies", "items"}


VOLATILE_SCHEMAS = ("ValidationError", "HTTPValidationError")

PROJECT_SCHEMAS = ("IndustryItem", "IndustrySnapshotData", "HistoryPoint")


def stable_view(document: dict) -> dict:
    """只保留跨框架版本稳定的部分：路径、参数、响应封装与本项目模型。

    FastAPI/pydantic 自动生成的 `ValidationError` 会在次要版本之间增删
    `input`/`ctx` 字段，若纳入逐字比对，同一份代码在不同 venv 里就会假失败。
    """

    view = json.loads(json.dumps(document))
    view.pop("openapi", None)
    schemas = view.get("components", {}).get("schemas", {})
    for name in VOLATILE_SCHEMAS:
        schemas.pop(name, None)
    return view


def test_committed_openapi_matches_running_app():
    assert OPENAPI_FILE.exists(), "docs/openapi.json 未随仓库提交"
    committed = json.loads(OPENAPI_FILE.read_text(encoding="utf-8"))
    assert str(committed["openapi"]).startswith("3."), "OpenAPI 文档版本异常"
    assert stable_view(committed) == stable_view(openapi_doc()), (
        "docs/openapi.json 与当前代码不一致，请运行 scripts/dump_openapi.py 重新生成"
    )


def test_committed_openapi_keeps_project_schemas():
    committed = json.loads(OPENAPI_FILE.read_text(encoding="utf-8"))
    schemas = committed["components"]["schemas"]
    missing = [name for name in PROJECT_SCHEMAS if name not in schemas]
    assert missing == [], f"docs/openapi.json 缺少本项目模型: {missing}"


def test_openapi_endpoint_serves_the_same_document(client):
    response = client.get("/openapi.json")
    assert response.status_code == 200
    assert response.json() == json.loads(json.dumps(openapi_doc()))


def test_docs_page_is_available(client):
    assert client.get("/docs").status_code == 200


def test_metadata():
    info = openapi_doc()["info"]
    assert info["title"] == API_TITLE
    assert info["version"] == API_VERSION


def test_envelope_shape_on_success(client, session):
    make_snapshot(session, snapshot_date=date(2026, 11, 30), counts=(10, 6))
    response = client.get(LATEST)
    assert response.headers["content-type"].startswith("application/json")
    body = response.json()
    assert set(body) == {"code", "message", "data"}
    assert body["code"] == 0
    assert body["message"] == "ok"


def test_error_envelope_keeps_http_status(client):
    response = client.get(HISTORY, params={"months": 30})
    assert response.status_code == 422
    assert set(response.json()) == {"code", "message", "data"}
    assert response.json()["code"] == 422


def test_response_declares_json_content_type(client):
    assert client.get(LATEST).headers["content-type"].startswith("application/json")
