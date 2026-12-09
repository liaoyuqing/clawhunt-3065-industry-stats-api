"""测试夹具：默认用内存 SQLite 快速自检，设 TEST_DATABASE_URL 即在真实 PG16 上跑同一套用例。"""

from __future__ import annotations

import os
import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import get_session
from app.main import create_app
from app.models import Base

TEST_DATABASE_URL_ENV = "TEST_DATABASE_URL"
FALLBACK_URL = "sqlite+pysqlite:///:memory:"

ORG_ID = uuid.UUID("11111111-1111-4111-8111-111111111111")
SITE_ID = uuid.UUID("22222222-2222-4222-8222-222222222222")


def database_url() -> str:
    return (os.environ.get(TEST_DATABASE_URL_ENV) or "").strip() or FALLBACK_URL


def is_postgres() -> bool:
    return database_url().startswith("postgresql")


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    url = database_url()
    if url.startswith("sqlite"):
        eng = create_engine(
            url,
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
            future=True,
        )
    else:
        eng = create_engine(url, pool_pre_ping=True, future=True)
    yield eng
    eng.dispose()


@pytest.fixture()
def schema(engine: Engine) -> Iterator[None]:
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield
    Base.metadata.drop_all(engine)


@pytest.fixture()
def session_factory(engine: Engine, schema: None) -> Iterator[sessionmaker[Session]]:
    yield sessionmaker(bind=engine, expire_on_commit=False, future=True)


@pytest.fixture()
def session(session_factory: sessionmaker[Session]) -> Iterator[Session]:
    session = session_factory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(session_factory: sessionmaker[Session]) -> Iterator[TestClient]:
    app = create_app()

    def override() -> Iterator[Session]:
        session = session_factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_session] = override
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
