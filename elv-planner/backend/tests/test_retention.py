"""Dọn file tải lên quá hạn và xóa file theo dự án."""

from __future__ import annotations

import os
import time
from datetime import datetime, timedelta, timezone

from app.services.uploads import purge_expired_uploads, purge_project_uploads


def _file(path, age_days: float):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"du lieu")
    stamp = time.time() - age_days * 86400
    os.utime(path, (stamp, stamp))
    return path


def test_xoa_file_qua_han_giu_file_moi(tmp_path):
    old = _file(tmp_path / "1" / "cu.dxf", age_days=100)
    new = _file(tmp_path / "1" / "moi.dxf", age_days=5)

    removed = purge_expired_uploads(tmp_path, retention_days=90, now=datetime.now(timezone.utc))

    assert removed == 1
    assert not old.exists()
    assert new.exists()


def test_xoa_thu_muc_rong_sau_khi_don(tmp_path):
    _file(tmp_path / "2" / "cu.pdf", age_days=200)

    purge_expired_uploads(tmp_path, retention_days=90, now=datetime.now(timezone.utc))

    assert not (tmp_path / "2").exists()


def test_thu_muc_khong_ton_tai_tra_ve_0(tmp_path):
    assert purge_expired_uploads(tmp_path / "khong-co", retention_days=90) == 0


def test_moc_thoi_gian_tuy_chinh(tmp_path):
    f = _file(tmp_path / "3" / "a.dxf", age_days=10)
    future = datetime.now(timezone.utc) + timedelta(days=11)

    assert purge_expired_uploads(tmp_path, retention_days=5, now=future) == 1
    assert not f.exists()


def test_xoa_toan_bo_file_cua_mot_du_an(tmp_path):
    _file(tmp_path / "9" / "a.dxf", age_days=0)

    purge_project_uploads(tmp_path, 9)

    assert not (tmp_path / "9").exists()
    purge_project_uploads(tmp_path, 9)  # gọi lại không lỗi
