"""File xuất tạm: DATA_DIR/exports/<project_id>/<tên ngẫu nhiên>.<đuôi>, dọn theo RETENTION_DAYS.

Tên file trên đĩa không chứa tên dự án (không có đường dẫn từ người dùng). Tên tải về được làm sạch riêng
và gửi qua Content-Disposition với filename* (UTF-8). Không ghi nội dung bản vẽ vào log.
"""

from __future__ import annotations

import os
import re
import secrets
import unicodedata
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

from app.settings import get_settings

ALLOWED_EXT = {"dxf", "xlsx", "pdf"}
MEDIA_TYPE = {
    "dxf": "image/vnd.dxf",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "pdf": "application/pdf",
}
_UNSAFE = re.compile(r'[\\/:*?"<>|\x00-\x1f\x7f]')
_ASCII_SAFE = re.compile(r"[^A-Za-z0-9._ -]")
MAX_NAME_CHARS = 80


def exports_root() -> Path:
    return get_settings().data_path / "exports"


def project_dir(project_id: int) -> Path:
    return exports_root() / str(int(project_id))


def write_export(project_id: int, data: bytes, ext: str) -> Path:
    """Ghi file tạm có tên ngẫu nhiên (ghi qua tệp .tmp rồi đổi tên để không đọc được file dở dang)."""
    if ext not in ALLOWED_EXT:
        raise ValueError("Đuôi file xuất không hợp lệ.")
    folder = project_dir(project_id)
    folder.mkdir(parents=True, exist_ok=True)
    name = f"{secrets.token_hex(16)}.{ext}"
    target = folder / name
    tmp = folder / f"{name}.tmp"
    tmp.write_bytes(data)
    os.replace(tmp, target)
    return target


def purge_expired(root: Path | None = None, retention_days: int | None = None,
                  now: datetime | None = None) -> int:
    """Xóa file xuất (và .tmp bỏ dở) cũ hơn số ngày lưu. Lỗi từng file được bỏ qua. Trả về số file đã xóa."""
    base = root or exports_root()
    days = retention_days if retention_days is not None else get_settings().retention_days
    cutoff = ((now or datetime.now(timezone.utc)) - timedelta(days=days)).timestamp()
    removed = 0
    if not base.is_dir():
        return 0
    for folder in base.iterdir():
        if not folder.is_dir():
            continue
        for entry in folder.iterdir():
            try:
                if entry.is_file() and entry.stat().st_mtime < cutoff:
                    entry.unlink()
                    removed += 1
            except OSError:
                continue
    return removed


def download_name(project_name: str, ext: str, issued: date) -> str:
    """Tên tải về có dấu, đã bỏ ký tự cấm trong tên file Windows/Unix và ký tự điều khiển."""
    base = _UNSAFE.sub(" ", project_name or "")
    base = re.sub(r"\s+", " ", base).strip().strip(".")[:MAX_NAME_CHARS].strip() or "Ban ve"
    return f"ELV - {base} - {issued:%Y%m%d}.{ext}"


def content_disposition(name: str) -> str:
    """attachment với tên ASCII dự phòng và filename* (UTF-8, mã hóa phần trăm) cho trình duyệt hiện đại."""
    folded = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    ascii_name = _ASCII_SAFE.sub("_", folded).strip() or "ban-ve"
    return f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(name, safe='')}"
