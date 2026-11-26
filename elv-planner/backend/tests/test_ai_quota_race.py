"""Hạn mức AI chống race: nhiều yêu cầu cùng lúc không được vượt giới hạn."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import func, select

import app.services.ai_quota as ai_quota
from app.db import get_sessionmaker
from app.db_models import AiUsage
from app.errors import AppError
from app.settings import get_settings
from tests.helpers import login_as


def _limit(monkeypatch, value: int) -> None:
    fake = get_settings().model_copy(update={"ai_calls_per_user_per_day": value})
    monkeypatch.setattr(ai_quota, "get_settings", lambda: fake)


def _try_consume(user_id: int) -> bool:
    with get_sessionmaker()() as db:
        try:
            ai_quota.consume(db, user_id, project_id=None, purpose="extract_plan")
            db.commit()
            return True
        except AppError:
            db.rollback()
            return False


def test_het_han_muc_thi_bao_429(client, monkeypatch):
    user_id = login_as(client, "ai_het")
    _limit(monkeypatch, 2)

    assert _try_consume(user_id) is True
    assert _try_consume(user_id) is True
    with get_sessionmaker()() as db:
        try:
            ai_quota.consume(db, user_id, project_id=None, purpose="extract_plan")
        except AppError as exc:
            assert exc.status_code == 429
        else:
            raise AssertionError("Phải báo lỗi khi hết hạn mức")


def test_con_lai_giam_dung_sau_moi_lan_goi(client, monkeypatch):
    user_id = login_as(client, "ai_dem")
    _limit(monkeypatch, 3)

    assert _try_consume(user_id) is True
    with get_sessionmaker()() as db:
        assert ai_quota.remaining_today(db, user_id) == 2


def test_nhieu_luong_cung_luc_khong_vuot_han_muc(client, monkeypatch):
    user_id = login_as(client, "ai_race")
    _limit(monkeypatch, 5)

    with ThreadPoolExecutor(max_workers=12) as pool:
        results = list(pool.map(_try_consume, [user_id] * 30))

    assert results.count(True) == 5
    with get_sessionmaker()() as db:
        rows = db.scalar(select(func.count(AiUsage.id)).where(AiUsage.user_id == user_id))
    assert rows == 5
