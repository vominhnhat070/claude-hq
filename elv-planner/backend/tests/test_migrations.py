"""Migration Alembic: head mới, cột session_version, bảng hạn mức AI, schema khớp model."""

from __future__ import annotations

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import inspect

from app.db import get_engine
from app.db_models import Base
from app.migrate import alembic_config


def test_head_la_migration_moi_nhat():
    script = ScriptDirectory.from_config(alembic_config())
    heads = script.get_heads()

    assert len(heads) == 1
    assert heads[0] != "b1ff8f8d42fb"


def test_users_co_cot_session_version_va_bang_han_muc_ai(client):
    inspector = inspect(get_engine())

    columns = {c["name"] for c in inspector.get_columns("users")}
    assert "session_version" in columns
    assert "ai_quota_daily" in inspector.get_table_names()


def test_schema_khop_voi_model(client):
    with get_engine().connect() as conn:
        diffs = compare_metadata(MigrationContext.configure(conn), Base.metadata)

    assert diffs == []


def test_downgrade_roi_upgrade_lai_khong_loi(client):
    config = alembic_config()
    command.downgrade(config, "b1ff8f8d42fb")
    try:
        assert "ai_quota_daily" not in inspect(get_engine()).get_table_names()
    finally:
        command.upgrade(config, "head")

    assert "ai_quota_daily" in inspect(get_engine()).get_table_names()
