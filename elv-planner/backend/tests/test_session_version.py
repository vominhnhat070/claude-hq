"""Thu hồi phiên phía server: session_version trong token, đăng xuất, đổi mật khẩu, khóa, tên cookie."""

from __future__ import annotations

from sqlalchemy import select

import app.auth.session as session_mod
from app.auth.session import issue_session_token, load_session_user, session_cookie_name
from app.db import get_sessionmaker
from app.db_models import User
from app.services import users as users_svc
from app.settings import get_settings
from tests.helpers import csrf, login, login_as, make_user


def _patch_cookie_secure(monkeypatch, secure: bool) -> None:
    fake = get_settings().model_copy(update={"cookie_secure": secure})
    monkeypatch.setattr(session_mod, "get_settings", lambda: fake)


def _session_version(username: str) -> int:
    with get_sessionmaker()() as db:
        return db.scalar(select(User.session_version).where(User.username == username))


def test_dang_xuat_tang_session_version_va_vo_hieu_hoa_token_cu(client):
    login_as(client, "sv1")
    name = session_cookie_name()
    old_token = client.cookies.get(name)
    before = _session_version("sv1")

    response = client.post("/api/auth/logout", headers=csrf(client))

    assert response.status_code == 200
    assert _session_version("sv1") == before + 1
    replay = client.get("/api/auth/me", headers={"Cookie": f"{name}={old_token}"})
    assert replay.status_code == 401


def test_doi_mat_khau_vo_hieu_hoa_phien_cu(client):
    user_id = make_user("sv2")
    with get_sessionmaker()() as db:
        user = db.get(User, user_id)
        token = issue_session_token(user)
        assert load_session_user(db, token) is not None

        users_svc.update_user(
            db,
            admin=user,
            target=user,
            is_active=None,
            role=None,
            password="Mat-khau-moi-2026",
            ip=None,
        )
        db.commit()

    with get_sessionmaker()() as db:
        assert load_session_user(db, token) is None


def test_khoa_tai_khoan_vo_hieu_hoa_phien_cu(client):
    user_id = make_user("sv3", role="admin")
    other_id = make_user("sv4")
    with get_sessionmaker()() as db:
        token = issue_session_token(db.get(User, other_id))
        admin = db.get(User, user_id)
        users_svc.update_user(
            db, admin=admin, target=db.get(User, other_id), is_active=False, role=None, password=None, ip=None
        )
        db.commit()

    with get_sessionmaker()() as db:
        assert load_session_user(db, token) is None


def test_doi_vai_tro_vo_hieu_hoa_phien_cu(client):
    admin_id = make_user("sv5", role="admin")
    user_id = make_user("sv6")
    with get_sessionmaker()() as db:
        token = issue_session_token(db.get(User, user_id))
        users_svc.update_user(
            db, admin=db.get(User, admin_id), target=db.get(User, user_id),
            is_active=None, role="admin", password=None, ip=None,
        )
        db.commit()

    with get_sessionmaker()() as db:
        assert load_session_user(db, token) is None


def test_token_khong_co_session_version_bi_tu_choi(client):
    user_id = make_user("sv7")
    with get_sessionmaker()() as db:
        user = db.get(User, user_id)
        legacy = session_mod._serializer().dumps({"uid": user.id, "pf": "dau-van-tay-cu"})

        assert load_session_user(db, legacy) is None


def test_ten_cookie_co_tien_to_host_khi_secure(monkeypatch):
    _patch_cookie_secure(monkeypatch, True)

    assert session_cookie_name() == "__Host-elv_session"


def test_ten_cookie_giu_nguyen_khi_chay_http(monkeypatch):
    _patch_cookie_secure(monkeypatch, False)

    assert session_cookie_name() == "elv_session"


def test_dang_nhap_secure_dat_cookie_tien_to_host(client, monkeypatch):
    _patch_cookie_secure(monkeypatch, True)
    make_user("sv8")

    response = login(client, "sv8")

    assert response.status_code == 200
    headers = response.headers.get_list("set-cookie")
    session_header = [h for h in headers if h.startswith("__Host-elv_session=")]
    assert session_header, headers
    assert "Secure" in session_header[0]
    assert "Path=/" in session_header[0]
    assert "HttpOnly" in session_header[0]
