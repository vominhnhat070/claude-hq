"""Quản lý file tải lên: thư mục theo dự án, xóa theo dự án, dọn file quá RETENTION_DAYS.

Thư mục: <DATA_DIR>/uploads/<project_id>/. Tác vụ định kỳ nằm trong app.services.maintenance.
Lỗi với một file (bị khóa, không đọc được) được ghi log và bỏ qua, không dừng cả đợt dọn.
"""

from __future__ import annotations

import logging
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.settings import get_settings

logger = logging.getLogger("app.uploads")


def uploads_dir() -> Path:
    return get_settings().data_path / "uploads"


def purge_project_uploads(root: Path, project_id: int) -> None:
    folder = root / str(int(project_id))
    shutil.rmtree(folder, ignore_errors=True)


def _mtime(path: Path) -> float:
    return path.stat().st_mtime


def _remove(path: Path) -> None:
    path.unlink(missing_ok=True)


def purge_expired_uploads(
    root: Path, retention_days: int, now: datetime | None = None
) -> int:
    """Xóa file có thời điểm sửa cuối trước mốc (now - retention_days). Trả về số file đã xóa."""
    if not root.exists():
        return 0
    now = now or datetime.now(timezone.utc)
    cutoff = (now - timedelta(days=retention_days)).timestamp()
    removed = 0
    failed = 0
    for path in root.rglob("*"):
        if path.is_symlink() or not path.is_file():
            continue
        try:
            if _mtime(path) >= cutoff:
                continue
            _remove(path)
            removed += 1
        except OSError as exc:
            failed += 1
            logger.warning(
                "Không dọn được một file tải lên",
                extra={"event": "retention_file_error", "error_type": type(exc).__name__},
            )
    if failed:
        logger.warning(
            "Có file chưa dọn được trong đợt này",
            extra={"event": "retention_partial", "count": failed},
        )
    directories = sorted(
        (p for p in root.rglob("*") if p.is_dir() and not p.is_symlink()),
        key=lambda p: len(p.parts),
        reverse=True,
    )
    for directory in directories:
        try:
            directory.rmdir()
        except OSError:
            continue
    return removed
