"""迁移：单一 head；离线 DDL 覆盖全部表、列、索引与命名约束。"""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory

from app.models import Base

ROOT = Path(__file__).resolve().parents[1]
STANDARD_COLUMNS = {
    "id",
    "org_id",
    "site_id",
    "created_at",
    "created_by",
    "updated_at",
    "deleted_at",
}


def alembic_config() -> Config:
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "alembic"))
    return config


def test_single_head_revision():
    script = ScriptDirectory.from_config(alembic_config())
    assert script.get_heads() == ["0001_industry_stats"]


def test_chain_starts_from_empty_database():
    script = ScriptDirectory.from_config(alembic_config())
    revisions = list(script.walk_revisions())
    assert len(revisions) == 1
    assert revisions[0].down_revision is None


def test_offline_ddl_covers_tables_and_columns(monkeypatch, capsys):
    monkeypatch.setenv("ALEMBIC_DATABASE_URL", "sqlite+pysqlite://")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    command.upgrade(alembic_config(), "head", sql=True)
    ddl = capsys.readouterr().out.lower()
    for table in Base.metadata.tables.values():
        assert f"create table {table.name}" in ddl
        for column in table.columns:
            assert f"{column.name} " in ddl or f"{column.name}\n" in ddl, column.name


def test_offline_ddl_carries_named_constraints_and_indexes(monkeypatch, capsys):
    monkeypatch.setenv("ALEMBIC_DATABASE_URL", "sqlite+pysqlite://")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    command.upgrade(alembic_config(), "head", sql=True)
    ddl = capsys.readouterr().out.lower()
    for expected in (
        "pk_industry_snapshot",
        "pk_industry_snapshot_item",
        "uq_industry_snapshot_item_snapshot_code",
        "fk_industry_snapshot_item_snapshot_id",
        "ck_industry_snapshot_total_non_negative",
        "ck_industry_snapshot_item_count_non_negative",
        "ix_industry_snapshot_site_published_date",
        "ix_industry_snapshot_item_snapshot_id",
    ):
        assert expected in ddl, expected


def test_business_tables_follow_the_shared_column_convention():
    for table in Base.metadata.tables.values():
        assert STANDARD_COLUMNS <= set(table.columns.keys()), table.name
