"""Đăng nhập, khóa tạm, phiên, mật khẩu."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.db import get_sessionmaker
from app.db_models import LoginAttempt, User
from tests.helpers import PASSWORD, TEST_IP, csrf, login, login_as, make_user


def test_dang_nhap_dung_tra_ve_nguoi_dung(client):
    make_user("an.nguyen", full_name="Nguyễn Văn An")

    response = login(client, "an.nguyen")

    assert response.status_code == 200
    user = response.json()["user"]
    assert user["username"] == "an.nguyen"
    assert user["full_name"] == "Nguyễn Văn An"
    assert user["role"] == "user"
    assert isinstance(user["ai_calls_remaining_today"], int)
    assert "password" not in str(user) and "password_hash" not in user


def test_me_tra_ve_nguoi_dung_hien_tai(client):
    login_as(client, "binh")

    response = client.get("/api/auth/me")

    assert response.status_code == 200
    assert response.json()["username"] == "binh"


def test_chua_dang_nhap_thi_me_tra_401(client):
    response = client.get("/api/auth/me")

    assert response.status_code == 401
    assert response.json()["detail"]


def test_sai_mat_khau_va_tai_khoan_khong_ton_tai_cung_thong_bao(client):
    make_user("chi")

    wrong_password = login(client, "chi", "sai-mat-khau-xyz")
    unknown_user = login(client, "khong-co-ai", "sai-mat-khau-xyz")

    assert wrong_password.status_code == unknown_user.status_code == 401
    assert wrong_password.json() == unknown_user.json()
    assert "không đúng" in wrong_password.json()["detail"]


def test_khoa_sau_5_lan_sai_ke_ca_mat_khau_dung(client):
    make_user("dung")
    for _ in range(5):
        assert login(client, "dung", "sai-mat-khau-xyz").status_code == 401

    response = login(client, "dung")

    assert response.status_code == 429
    assert "15 phút" in response.json()["detail"]


def test_khoa_tu_het_sau_15_phut(client):
    make_user("emy")
    old = datetime.now(timezone.utc) - timedelta(minutes=16)
    with get_sessionmaker()() as db:
        for _ in range(5):
            db.add(
                LoginAttempt(
                    username="emy", ip=TEST_IP, success=False, reason="bad_password", created_at=old
                )
            )
        db.commit()

    assert login(client, "emy").status_code == 200


def test_dang_nhap_thanh_cong_reset_bo_dem_sai(client):
    make_user("gia")
    for _ in range(3):
        login(client, "gia", "sai-mat-khau-xyz")
    assert login(client, "gia").status_code == 200

    for _ in range(3):
        assert login(client, "gia", "sai-mat-khau-xyz").status_code == 401
    assert login(client, "gia").status_code == 200


def test_tai_khoan_bi_vo_hieu_khong_dang_nhap_duoc(client):
    make_user("khanh", is_active=False)

    response = login(client, "khanh")

    assert response.status_code == 401


def test_dang_xuat_xoa_phien(client):
    login_as(client, "lan")

    response = client.post("/api/auth/logout", headers=csrf(client))

    assert response.status_code == 200
    assert client.get("/api/auth/me").status_code == 401


def test_khong_co_mat_khau_mac_dinh(client):
    with get_sessionmaker()() as db:
        assert db.scalar(select(User.id).limit(1)) is None
    for guess in ("admin", "123456", "password", "elv", "Admin@123"):
        assert login(client, "admin", guess).status_code == 401


def test_mat_khau_luu_duoi_dang_bam_argon2id(client):
    user_id = make_user("minh")

    with get_sessionmaker()() as db:
        stored = db.get(User, user_id).password_hash

    assert stored.startswith("$argon2id$")
    assert PASSWORD not in stored


def test_dang_nhap_ghi_nhan_lan_thu_va_cap_nhat_thoi_gian(client):
    user_id = make_user("nam")
    login(client, "nam", "sai-mat-khau-xyz")
    login(client, "nam")

    with get_sessionmaker()() as db:
        attempts = db.scalars(select(LoginAttempt).where(LoginAttempt.username == "nam")).all()
        user = db.get(User, user_id)

    assert sorted(a.success for a in attempts) == [False, True]
    assert user.last_login_at is not None
