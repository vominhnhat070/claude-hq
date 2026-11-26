"""Dọn file xuất tạm (DATA_DIR/exports) trong tác vụ định kỳ: đúng hạn, không theo liên kết, chịu lỗi từng file."""

from __future__ import annotations

import os
import pathlib
from datetime import datetime, timedelta, timezone

import pytest

from app.services import maintenance as M

NOW = datetime(2026, 11, 20, 12, 0, tzinfo=timezone.utc)


def _touch(path: pathlib.Path, age_days: float) -> pathlib.Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x")
    mtime = (NOW - timedelta(days=age_days)).timestamp()
    os.utime(path, (mtime, mtime))
    return path


def test_xoa_file_qua_han_va_giu_file_moi(tmp_path):
    root = tmp_path / "exports"
    old = _touch(root / "7" / "a.dxf", 120)
    tmp_old = _touch(root / "7" / "b.xlsx.tmp", 120)
    new = _touch(root / "7" / "c.pdf", 5)
    assert M.purge_export_files(root, 90, now=NOW) == 2
    assert not old.exists() and not tmp_old.exists()
    assert new.exists()


def test_thu_muc_goc_khong_ton_tai_hoac_khong_phai_thu_muc(tmp_path):
    assert M.purge_export_files(tmp_path / "khong-co", 90, now=NOW) == 0
    not_dir = _touch(tmp_path / "file-thuong", 500)
    assert M.purge_export_files(not_dir, 90, now=NOW) == 0
    assert not_dir.exists()


def _symlink_or_skip(link: pathlib.Path, target: pathlib.Path, is_dir: bool) -> None:
    try:
        os.symlink(target, link, target_is_directory=is_dir)
    except (OSError, NotImplementedError) as exc:  # Windows cần quyền tạo liên kết
        pytest.skip(f"không tạo được liên kết trên máy này: {exc}")


def test_khong_theo_symlink_file_hay_thu_muc_ra_ngoai(tmp_path):
    root = tmp_path / "exports"
    outside = tmp_path / "ngoai"
    outside_file = _touch(outside / "bi-mat.dxf", 500)
    outside_nested = _touch(outside / "sub" / "khac.pdf", 500)
    (root / "7").mkdir(parents=True)
    _symlink_or_skip(root / "7" / "lien-ket.dxf", outside_file, is_dir=False)
    _symlink_or_skip(root / "lien-ket-thu-muc", outside, is_dir=True)

    removed = M.purge_export_files(root, 90, now=NOW)

    assert removed == 0
    assert outside_file.exists() and outside_nested.exists()
    assert (root / "7" / "lien-ket.dxf").is_symlink()


def test_loi_mot_file_khong_dung_dot_don_dep(tmp_path, monkeypatch):
    root = tmp_path / "exports"
    bad = _touch(root / "1" / "bi-khoa.dxf", 300)
    good = _touch(root / "1" / "xoa-duoc.pdf", 300)
    original = pathlib.Path.unlink

    def flaky(self, *args, **kwargs):
        if self.name == "bi-khoa.dxf":
            raise PermissionError("file đang được mở")
        return original(self, *args, **kwargs)

    monkeypatch.setattr(pathlib.Path, "unlink", flaky)
    assert M.purge_export_files(root, 90, now=NOW) == 1
    assert bad.exists() and not good.exists()


def test_run_maintenance_once_don_ca_exports(app_client):
    """Tác vụ định kỳ thật: file quá hạn trong DATA_DIR/exports bị xóa, kết quả có khóa exports."""
    from app.settings import get_settings

    settings = get_settings()
    now = datetime.now(timezone.utc)
    old = _touch(settings.data_path / "exports" / "99" / "cu.xlsx", settings.retention_days + 30)
    fresh = _touch(settings.data_path / "exports" / "99" / "moi.xlsx", 0)
    counts = M.run_maintenance_once(now=now)
    assert counts["exports"] >= 1
    assert "login_attempts" in counts and "files" in counts
    assert not old.exists()
    assert fresh.exists()
