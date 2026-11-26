"""Khóa theo tài khoản (không kèm IP), thông báo theo cấu hình, dọn login_attempts cũ."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select

import app.auth.lockout as lockout
from app.db import get_sessionmaker
from app.db_models import LoginAttempt
from app.settings import get_settings
from tests.helpers import PASSWORD, TEST_IP, login, make_user

OTHER_IP = "203.0.113.9"


def _seed_failures(username: str, count: int, ip: str, age_minutes: float = 0) -> None:
    when = datetime.now(timezone.utc) - timedelta(minutes=age_minutes)
    with get_sessionmaker()() as db:
        for _ in range(count):
            db.add(
                LoginAttempt(
                    username=username, ip=ip, success=False, reason="bad_password", created_at=when
                )
            )
        db.commit()


def test_khoa_tai_khoan_sau_20_lan_sai_tu_nhieu_ip(client):
    make_user("tuan")
    _seed_failures("tuan", 20, OTHER_IP)

    response = login(client, "tuan")

    assert response.status_code == 429
    assert "60 phút" in response.json()["detail"]


def test_19_lan_sai_chua_khoa_tai_khoan(client):
    make_user("lam")
    _seed_failures("lam", 19, OTHER_IP)

    assert login(client, "lam").status_code == 200


def test_khoa_tai_khoan_khong_anh_huong_tai_khoan_khac(client):
    make_user("mai")
    make_user("nga")
    _seed_failures("mai", 20, OTHER_IP)

    assert login(client, "nga").status_code == 200


def test_khoa_tai_khoan_het_sau_cua_so_thoi_gian(client):
    make_user("oanh")
    _seed_failures("oanh", 20, OTHER_IP, age_minutes=61)

    assert login(client, "oanh").status_code == 200


def test_ten_khong_ton_tai_cung_bi_khoa_giong_tai_khoan_that(client):
    _seed_failures("ghost", 20, OTHER_IP)

    response = login(client, "ghost", "sai-mat-khau-xyz")

    assert response.status_code == 429


def test_thong_bao_khoa_tai_khoan_theo_cau_hinh(client, monkeypatch):
    make_user("kien")
    fake = get_settings().model_copy(update={"account_lock_window_minutes": 30})
    monkeypatch.setattr(lockout, "get_settings", lambda: fake)
    _seed_failures("kien", 20, OTHER_IP)

    response = login(client, "kien")

    assert response.status_code == 429
    assert "30 phút" in response.json()["detail"]


def test_thong_bao_khoa_ip_theo_cau_hinh(client, monkeypatch):
    make_user("hoa")
    fake = get_settings().model_copy(update={"login_window_minutes": 25})
    monkeypatch.setattr(lockout, "get_settings", lambda: fake)
    for _ in range(5):
        login(client, "hoa", "sai-mat-khau-xyz")

    response = login(client, "hoa")

    assert response.status_code == 429
    assert "25 phút" in response.json()["detail"]


def test_don_login_attempts_cu_giu_lai_ban_ghi_moi(client):
    now = datetime.now(timezone.utc)
    _seed_failures("cu", 3, OTHER_IP, age_minutes=24 * 60 * 3)
    _seed_failures("moi", 2, OTHER_IP, age_minutes=1)

    with get_sessionmaker()() as db:
        removed = lockout.purge_old_login_attempts(db, now=now)
        db.commit()
        remaining = db.scalar(select(func.count(LoginAttempt.id)))

    assert removed == 3
    assert remaining == 2


def test_mat_khau_dung_van_bi_khoa_khi_tai_khoan_bi_khoa(client):
    make_user("phuc")
    _seed_failures("phuc", 20, OTHER_IP)

    response = client.post(
        "/api/auth/login", json={"username": "phuc", "password": PASSWORD}
    )

    assert response.status_code == 429
    assert TEST_IP  # IP thử nghiệm không ảnh hưởng tới khóa theo tài khoản
