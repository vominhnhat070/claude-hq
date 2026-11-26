"""Cấu hình chung cho pytest.

Biến môi trường được đặt TRƯỚC khi import app, để mọi cấu hình đọc từ môi trường kiểm thử
(thư mục tạm, SQLite tạm, không giới hạn tốc độ, cookie không Secure vì TestClient dùng HTTP).
SECRET_KEY được sinh ngẫu nhiên mỗi lần chạy, không hardcode. Không có mật khẩu thật trong mã kiểm thử.
"""

from __future__ import annotations

import os
import secrets
import shutil
import tempfile
from pathlib import Path

import pytest

_TMP_DIR = Path(tempfile.mkdtemp(prefix="elv-test-"))
os.environ.update(
    {
        "ENV": "test",
        "DOMAIN": "localhost",
        "COOKIE_SECURE": "false",
        "DATA_DIR": str(_TMP_DIR),
        "DATABASE_URL": f"sqlite:///{(_TMP_DIR / 'test.db').as_posix()}",
        "RATE_LIMIT_ENABLED": "false",
        "SECRET_KEY": secrets.token_urlsafe(48),
        "AI_CALLS_PER_USER_PER_DAY": "50",
    }
)
TEST_BASE_URL = "http://localhost"


def pytest_sessionfinish(session, exitstatus):  # noqa: ARG001
    shutil.rmtree(_TMP_DIR, ignore_errors=True)


@pytest.fixture(scope="session")
def app_client():
    """TestClient dùng chung cho cả phiên, chạy lifespan (migration, tác vụ dọn file)."""
    from fastapi.testclient import TestClient

    from app.main import create_app

    app = create_app()
    with TestClient(app, base_url=TEST_BASE_URL, headers={"Origin": TEST_BASE_URL}) as client:
        yield client


@pytest.fixture
def client(app_client):
    """Mỗi test có cookie phiên riêng và cơ sở dữ liệu trống."""
    from app.db import get_engine
    from app.db_models import Base

    app_client.cookies.clear()
    with get_engine().begin() as conn:
        for table in reversed(Base.metadata.sorted_tables):
            conn.execute(table.delete())
    yield app_client
    app_client.cookies.clear()
