"""在真实数据库上执行迁移，并核对结果与模型元数据一致（PostgreSQL 16 为主要目标）。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from sqlalchemy import inspect, text  # noqa: E402

from app.models import Base  # noqa: E402
from scripts._db import build_engine, database_url, db_banner  # noqa: E402


def alembic_config() -> Config:
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "alembic"))
    return config


def reset_database(engine) -> None:
    with engine.begin() as connection:
        connection.execute(text("DROP TABLE IF EXISTS alembic_version"))
    Base.metadata.drop_all(engine)


def compare_schema(engine) -> int:
    failures = 0
    inspector = inspect(engine)
    tables = sorted(table for table in inspector.get_table_names() if table != "alembic_version")
    expected = sorted(Base.metadata.tables)
    print(f"tables_in_database={','.join(tables)}")
    print(f"tables_in_models={','.join(expected)}")
    if tables != expected:
        print("table_set_match=false")
        return 1
    print("table_set_match=true")

    for table_name in expected:
        db_columns = {column["name"]: column for column in inspector.get_columns(table_name)}
        model = Base.metadata.tables[table_name]
        model_columns = {column.name: column for column in model.columns}
        missing = sorted(set(model_columns) - set(db_columns))
        extra = sorted(set(db_columns) - set(model_columns))
        nullable_mismatch = sorted(
            name
            for name in model_columns
            if name in db_columns and bool(model_columns[name].nullable) != bool(db_columns[name]["nullable"])
        )
        indexes = sorted(index["name"] for index in inspector.get_indexes(table_name))
        uniques = sorted(
            constraint["name"] for constraint in inspector.get_unique_constraints(table_name)
        )
        foreign_keys = sorted(
            constraint["name"] for constraint in inspector.get_foreign_keys(table_name)
        )
        ok = not missing and not extra and not nullable_mismatch
        failures += 0 if ok else 1
        print(
            f"table={table_name} columns={len(db_columns)} missing={missing} extra={extra} "
            f"nullable_mismatch={nullable_mismatch} match={'true' if ok else 'false'}"
        )
        print(f"table={table_name} indexes={indexes}")
        print(f"table={table_name} unique_constraints={uniques}")
        print(f"table={table_name} foreign_keys={foreign_keys}")
    return failures


def main() -> int:
    url = database_url()
    os.environ["ALEMBIC_DATABASE_URL"] = url
    engine = build_engine(url)
    print(db_banner(engine))
    reset_database(engine)

    config = alembic_config()
    command.upgrade(config, "head")
    print("alembic_upgrade=ok head=0001_industry_stats")

    failures = compare_schema(engine)
    try:
        command.check(config)
        print("autogenerate_diff=none")
    except Exception as exc:  # noqa: BLE001 - 迁移与模型不一致时把差异原样打出来
        print("autogenerate_diff=detected")
        print(str(exc))
        failures += 1

    engine.dispose()
    print(f"failures={failures}")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
