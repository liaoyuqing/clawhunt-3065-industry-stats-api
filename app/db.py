"""数据库引擎与会话：连接串只从环境变量取，不在代码里写死。"""

from __future__ import annotations

from typing import Any, Iterator

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import ConfigError, Settings

_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def build_engine(url: str, *, sql_echo: bool = False) -> Engine:
    """按连接串建引擎；SQLite 用于无服务自测，PostgreSQL 用于集成与生产。"""
    kwargs: dict[str, Any] = {"future": True, "echo": sql_echo}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
        kwargs["poolclass"] = StaticPool
    else:
        kwargs["pool_pre_ping"] = True
    return create_engine(url, **kwargs)


def get_engine() -> Engine:
    global _engine
    if _engine is None:
        settings = Settings.from_env()
        _engine = build_engine(settings.database_url, sql_echo=settings.sql_echo)
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    global _session_factory
    if _session_factory is None:
        _session_factory = sessionmaker(
            bind=get_engine(), autoflush=False, expire_on_commit=False, future=True
        )
    return _session_factory


def get_session() -> Iterator[Session]:
    """FastAPI 依赖：一个请求一个 Session，请求结束即关闭。"""
    from app.errors import ApiError

    try:
        factory = get_session_factory()
    except ConfigError as exc:  # 没配数据库时给 503，而不是把 traceback 抛给调用方
        raise ApiError(503, "服务未配置数据库连接") from exc
    session = factory()
    try:
        yield session
    finally:
        session.close()


def reset_state() -> None:
    """测试用：丢弃缓存的引擎与会话工厂。"""
    global _engine, _session_factory
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _session_factory = None
