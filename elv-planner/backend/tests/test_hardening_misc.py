"""Gia cố nhỏ: create_admin dùng chung quy tắc tên, dọn file không dừng vì một file lỗi,
xóa file dự án chỉ sau khi commit."""

from __future__ import annotations

import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import select

import app.services.uploads as uploads
from app import create_admin
from app.db import get_sessionmaker
from app.db_models import Project, User
from app.services.uploads import purge_expired_uploads
from tests.helpers import csrf, login_as


# --- create_admin ---------------------------------------------------------------

def test_create_admin_tu_choi_ten_dang_nhap_khong_hop_le(client, monkeypatch):
    monkeypatch.setenv("ELV_ADMIN_PASSWORD", "Quan-tri-mat-khau-2026")

    for bad in ("ab", "quan tri", "quan<script>", "a" * 65):
        assert create_admin.main(["--username", bad]) == 1, bad


def test_create_admin_chuan_hoa_ten_nhu_api(client, monkeypatch):
    monkeypatch.setenv("ELV_ADMIN_PASSWORD", "Quan-tri-mat-khau-2026")

    assert create_admin.main(["--username", "  Quan.Tri  "]) == 0

    with get_sessionmaker()() as db:
        assert db.scalar(select(User.username).where(User.username == "quan.tri")) == "quan.tri"


# --- dọn file quá hạn -------------------------------------------------------------

def _file(path: Path, age_days: float) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"du lieu")
    stamp = time.time() - age_days * 86400
    os.utime(path, (stamp, stamp))
    return path


def test_loi_mot_file_khong_dung_viec_don(tmp_path, monkeypatch):
    locked = _file(tmp_path / "1" / "a.dxf", age_days=100)
    other = _file(tmp_path / "1" / "b.dxf", age_days=100)
    real_remove = uploads._remove

    def flaky(path: Path) -> None:
        if path.name == "a.dxf":
            raise PermissionError("tệp đang bị khóa")
        real_remove(path)

    monkeypatch.setattr(uploads, "_remove", flaky)

    removed = purge_expired_uploads(tmp_path, retention_days=90, now=datetime.now(timezone.utc))

    assert removed == 1
    assert locked.exists()
    assert not other.exists()


def test_loi_stat_mot_file_van_don_cac_file_con_lai(tmp_path, monkeypatch):
    broken = _file(tmp_path / "2" / "hong.dxf", age_days=100)
    ok = _file(tmp_path / "2" / "tot.dxf", age_days=100)
    real_mtime = uploads._mtime

    def flaky_mtime(path: Path) -> float:
        if path == broken:
            raise OSError("không đọc được")
        return real_mtime(path)

    monkeypatch.setattr(uploads, "_mtime", flaky_mtime)

    removed = purge_expired_uploads(tmp_path, retention_days=90, now=datetime.now(timezone.utc))

    assert removed == 1
    assert broken.exists()
    assert not ok.exists()


# --- xóa file sau khi commit -------------------------------------------------------

def test_xoa_du_an_chi_xoa_file_sau_khi_commit(client, monkeypatch):
    login_as(client, "xoa_file")
    project_id = client.post(
        "/api/projects", json={"name": "Xóa file"}, headers=csrf(client)
    ).json()["id"]
    import app.routers.projects as router_mod

    seen = {}

    def spy(root, pid):  # noqa: ARG001
        with get_sessionmaker()() as db:
            seen["committed"] = db.get(Project, pid).deleted_at is not None

    monkeypatch.setattr(router_mod, "purge_project_uploads", spy)

    response = client.delete(f"/api/projects/{project_id}", headers=csrf(client))

    assert response.status_code == 204
    assert seen.get("committed") is True
