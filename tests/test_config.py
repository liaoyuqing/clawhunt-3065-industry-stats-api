"""配置：连接串只从环境变量来；缺配置时接口给 503 而不是堆栈。"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import app.db as db_module
from app.config import ConfigError, Settings
from app.main import create_app

APP_DIR = Path(__file__).resolve().parents[1] / "app"


def test_missing_database_url_is_rejected():
    with pytest.raises(ConfigError):
        Settings.from_env({})


def test_url_without_scheme_is_rejected():
    with pytest.raises(ConfigError):
        Settings.from_env({"DATABASE_URL": "not-a-sqlalchemy-url"})


def test_sqlite_url_is_accepted_and_echo_defaults_off():
    settings = Settings.from_env({"DATABASE_URL": "sqlite+pysqlite:///:memory:"})
    assert settings.database_url == "sqlite+pysqlite:///:memory:"
    assert settings.sql_echo is False


@pytest.mark.parametrize("raw", ["1", "true", "TRUE", "yes", "on"])
def test_sql_echo_truthy_values(raw):
    assert Settings.from_env({"DATABASE_URL": "sqlite+pysqlite://", "SQL_ECHO": raw}).sql_echo is True


@pytest.mark.parametrize("raw", ["0", "false", "off", "", "  "])
def test_sql_echo_falsy_values(raw):
    assert Settings.from_env({"DATABASE_URL": "sqlite+pysqlite://", "SQL_ECHO": raw}).sql_echo is False


def test_package_contains_no_connection_string_literal():
    offenders = []
    for path in APP_DIR.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        if "postgresql://" in text or "postgresql+psycopg://" in text:
            offenders.append(path.name)
    assert offenders == [], f"连接串字面量不应出现在代码里: {offenders}"


def test_missing_configuration_returns_503(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("SQL_ECHO", raising=False)
    db_module.reset_state()
    try:
        with TestClient(create_app()) as client:
            response = client.get("/api/site/industry-stats")
        assert response.status_code == 503
        assert response.json() == {
            "code": 503,
            "message": "服务未配置数据库连接",
            "data": None,
        }
    finally:
        db_module.reset_state()
