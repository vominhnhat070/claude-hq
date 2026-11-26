"""Lệnh tạo quản trị viên: không có mật khẩu mặc định, nhận mật khẩu từ biến môi trường cho CI."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app import create_admin
from app.auth.passwords import verify_password
from app.db import get_sessionmaker
from app.db_models import User


def _user(username: str) -> User | None:
    with get_sessionmaker()() as db:
        return db.scalar(select(User).where(User.username == username))


def test_tao_admin_bang_bien_moi_truong(client, monkeypatch):
    monkeypatch.setenv("ELV_ADMIN_PASSWORD", "Quan-tri-mat-khau-2026")

    code = create_admin.main(["--username", "quan.tri"])

    assert code == 0
    user = _user("quan.tri")
    assert user is not None and user.role == "admin"
    assert verify_password(user.password_hash, "Quan-tri-mat-khau-2026")


def test_mat_khau_ngan_khong_tao_tai_khoan(client, monkeypatch):
    monkeypatch.setenv("ELV_ADMIN_PASSWORD", "ngan")

    code = create_admin.main(["--username", "quan.tri2"])

    assert code == 1
    assert _user("quan.tri2") is None


def test_khong_co_mat_khau_va_khong_tuong_tac_thi_khong_tao(client, monkeypatch):
    monkeypatch.delenv("ELV_ADMIN_PASSWORD", raising=False)

    def no_tty(prompt=""):
        raise EOFError

    monkeypatch.setattr(create_admin, "getpass", no_tty)
    monkeypatch.setattr("builtins.input", no_tty)

    code = create_admin.main(["--username", "quan.tri3"])

    assert code == 1
    assert _user("quan.tri3") is None


def test_ten_dang_nhap_da_ton_tai_bao_loi(client, monkeypatch):
    monkeypatch.setenv("ELV_ADMIN_PASSWORD", "Quan-tri-mat-khau-2026")
    assert create_admin.main(["--username", "trung.lap"]) == 0

    assert create_admin.main(["--username", "trung.lap"]) == 1


def test_khong_co_mat_khau_mac_dinh_trong_ma():
    from pathlib import Path

    source = Path(create_admin.__file__).read_text(encoding="utf-8")
    assert "admin123" not in source.lower()
    assert "password=\"" not in source.lower()
