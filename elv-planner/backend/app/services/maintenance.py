"""Tác vụ định kỳ (mỗi giờ, chạy trong lifespan): dọn file tải lên quá hạn và lượt đăng nhập cũ.

Lỗi trong một đợt được ghi log và không làm dừng vòng lặp. Thiết kế cho một worker
(xem ASSUMPTIONS.md và DEPLOY.md).
"""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.auth.lockout import purge_old_login_attempts
from app.db import get_sessionmaker
from app.export.storage import exports_root
from app.services.uploads import purge_expired_uploads, uploads_dir
from app.settings import get_settings

logger = logging.getLogger("app.maintenance")


def _is_link(path: Path) -> bool:
    """Symlink, và junction trên Windows (Python 3.12 có is_junction)."""
    if path.is_symlink():
        return True
    is_junction = getattr(path, "is_junction", None)
    return bool(is_junction and is_junction())


def purge_export_files(root: Path, retention_days: int, now: datetime | None = None) -> int:
    """Xóa file xuất tạm (DATA_DIR/exports/<project>/...) cũ hơn số ngày lưu. Trả về số file đã xóa.

    An toàn:
    - Không theo symlink hay junction, cả file lẫn thư mục con. Không xóa gì ngoài thư mục exports.
    - Chỉ xóa file thường (kể cả file .tmp bỏ dở) nằm trong thư mục con của root.
    - Lỗi OSError từng file hoặc từng thư mục được bỏ qua (ghi log), không dừng cả đợt.
    """
    try:
        if not root.is_dir() or _is_link(root):
            return 0
        cutoff = ((now or datetime.now(timezone.utc)) - timedelta(days=retention_days)).timestamp()
        folders = list(root.iterdir())
    except OSError:
        logger.error("Không đọc được thư mục xuất", extra={"event": "maintenance_error", "error_type": "OSError"})
        return 0
    removed = 0
    for folder in folders:
        try:
            if _is_link(folder) or not folder.is_dir():
                continue
            entries = list(folder.iterdir())
        except OSError:
            continue
        for entry in entries:
            try:
                if _is_link(entry) or not entry.is_file():
                    continue
                if entry.stat().st_mtime >= cutoff:
                    continue
                entry.unlink()
                removed += 1
            except OSError:
                continue
    return removed


def run_maintenance_once(now: datetime | None = None) -> dict[str, int]:
    settings = get_settings()
    files = purge_expired_uploads(uploads_dir(), settings.retention_days, now=now)
    exports = purge_export_files(exports_root(), settings.retention_days, now=now)
    with get_sessionmaker()() as db:
        attempts = purge_old_login_attempts(db, now=now)
        db.commit()
    return {"files": files, "exports": exports, "login_attempts": attempts}


async def maintenance_loop(interval_seconds: int = 3600) -> None:
    while True:
        try:
            started = time.perf_counter()
            counts = await asyncio.to_thread(run_maintenance_once)
            logger.info(
                "Đã chạy tác vụ bảo trì định kỳ",
                extra={
                    "event": "maintenance",
                    "count": counts["files"],
                    "exports": counts["exports"],
                    "duration_ms": round((time.perf_counter() - started) * 1000, 1),
                },
            )
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001
            logger.error(
                "Lỗi khi chạy tác vụ bảo trì",
                extra={"event": "maintenance_error", "error_type": type(exc).__name__},
            )
        await asyncio.sleep(interval_seconds)
