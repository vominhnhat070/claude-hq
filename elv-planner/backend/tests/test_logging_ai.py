"""Log không chứa mật khẩu; hạn mức lượt gọi AI theo ngày."""

from __future__ import annotations

import logging
from datetime import datetime, timezone

import pytest

from app.db import get_sessionmaker
from app.db_models import AiUsage
from app.errors import AppError
from app.logging_setup import JsonFormatter
from app.services import ai_quota
from tests.helpers import PASSWORD, login, login_as, make_user


def test_dang_nhap_khong_ghi_mat_khau_vao_log(client, caplog):
    make_user("log_user")
    with caplog.at_level(logging.DEBUG):
        login(client, "log_user", PASSWORD)
        login(client, "log_user", "sai-mat-khau-khac-2026")

    assert PASSWORD not in caplog.text
    assert "sai-mat-khau-khac-2026" not in caplog.text


def test_dinh_dang_log_la_json_hop_le():
    record = logging.LogRecord("app", logging.INFO, __file__, 1, "http_request", None, None)
    record.event = "http_request"
    record.status = 200
    import json

    line = JsonFormatter().format(record)
    data = json.loads(line)

    assert data["msg"] == "http_request"
    assert data["status"] == 200
    assert data["level"] == "INFO"


def test_het_luot_ai_bi_chan(client):
    user_id = login_as(client, "ai_user")
    with get_sessionmaker()() as db:
        for _ in range(50):
            ai_quota.consume(db, user_id, project_id=None, purpose="extract_plan")
        db.commit()

    with get_sessionmaker()() as db:
        assert ai_quota.remaining_today(db, user_id) == 0
        with pytest.raises(AppError) as info:
            ai_quota.consume(db, user_id, project_id=None, purpose="extract_plan")

    assert info.value.status_code == 429
    assert "hết" in info.value.message


def test_luot_ai_con_thi_ghi_nhan(client):
    user_id = login_as(client, "ai_user2")

    with get_sessionmaker()() as db:
        before = ai_quota.remaining_today(db, user_id)
        ai_quota.consume(db, user_id, project_id=None, purpose="chat")
        db.commit()
        after = ai_quota.remaining_today(db, user_id)

    assert after == before - 1
