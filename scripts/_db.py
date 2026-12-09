"""脚本共用：从环境变量取连接串、建引擎。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.engine import Engine  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402


def database_url() -> str:
    url = (os.environ.get("TEST_DATABASE_URL") or os.environ.get("DATABASE_URL") or "").strip()
    return url or "sqlite+pysqlite:///:memory:"


def build_engine(url: str | None = None, *, echo: bool = False) -> Engine:
    target = url or database_url()
    if target.startswith("sqlite"):
        return create_engine(
            target,
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
            future=True,
        )
    return create_engine(target, pool_pre_ping=True, future=True)


def db_banner(engine: Engine) -> str:
    """只描述数据库种类与版本，不含主机、库名以外的连接信息。"""
    with engine.connect() as connection:
        dialect = connection.dialect.name
        if dialect == "postgresql":
            version = connection.execute(text("select version()")).scalar_one()
            short = " ".join(str(version).split(" ")[:2])
            return f"dialect={dialect} server_version={short}"
        return f"dialect={dialect} server_version=n/a (sqlite)"
