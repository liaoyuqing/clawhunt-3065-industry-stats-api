"""只读：两个接口只挂 GET，写方法一律 405，OpenAPI 里没有写操作。"""

from __future__ import annotations

import pytest

from app.main import app

LATEST = "/api/site/industry-stats"
HISTORY = "/api/site/industry-stats/history"


@pytest.mark.parametrize("method", ["post", "put", "patch", "delete"])
@pytest.mark.parametrize("path", [LATEST, HISTORY])
def test_write_methods_return_405(client, method, path):
    response = getattr(client, method)(path)
    assert response.status_code == 405, response.text
    assert response.json()["code"] == 405


def test_openapi_has_no_write_operation():
    operations = {
        operation
        for path in app.openapi()["paths"].values()
        for operation in path
    }
    assert operations == {"get"}


def test_only_two_public_paths():
    assert set(app.openapi()["paths"]) == {LATEST, HISTORY}


def test_router_has_no_write_routes():
    app_routes = [route for route in app.routes if getattr(route, "methods", None)]
    write_routes = [
        route.path
        for route in app_routes
        if set(route.methods) - {"GET", "HEAD"}
    ]
    assert write_routes == []


def test_history_has_no_drilldown_parameter_in_schema():
    parameters = app.openapi()["paths"][HISTORY]["get"]["parameters"]
    assert [parameter["name"] for parameter in parameters] == ["months"]
