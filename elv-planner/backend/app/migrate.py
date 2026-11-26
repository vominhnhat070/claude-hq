"""Chạy migration Alembic lên phiên bản mới nhất. Dùng khi khởi động và trong lệnh triển khai."""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config

BACKEND_DIR = Path(__file__).resolve().parents[1]


def alembic_config() -> Config:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    return config


def run_migrations() -> None:
    command.upgrade(alembic_config(), "head")
