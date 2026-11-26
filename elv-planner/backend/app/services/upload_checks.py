"""Kiểm tra file tải lên: tên an toàn, đuôi được phép, magic bytes khớp đuôi, mã file ngẫu nhiên.

Không tin Content-Type do trình duyệt gửi. Nội dung file quyết định loại file.
"""

from __future__ import annotations

import re
import secrets
from pathlib import Path

from app.errors import AppError

# Đuôi được phép -> loại file nội bộ.
ALLOWED_EXTENSIONS = {
    ".dxf": "dxf",
    ".dwg": "dwg",
    ".pdf": "pdf",
    ".jpg": "image",
    ".jpeg": "image",
    ".png": "image",
}
FILE_ID_RE = re.compile(r"^[0-9a-f]{32}$")
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")
_DXF_SECTION_RE = re.compile(rb"(?m)^\s*0\s*\r?\n\s*SECTION\s*\r?$")
_DWG_RE = re.compile(rb"^AC10\d{2}")
_MAGIC = {
    "pdf": (b"%PDF-",),
    "image_jpg": (b"\xff\xd8\xff",),
    "image_png": (b"\x89PNG\r\n\x1a\n",),
}
UNSUPPORTED_MSG = "Định dạng không được hỗ trợ. Chỉ nhận .dxf, .dwg, .pdf, .jpg, .jpeg, .png."


def sanitize_filename(raw: str | None) -> str:
    """Chỉ giữ tên file (bỏ thư mục), bỏ ký tự điều khiển, cắt độ dài. Không bao giờ rỗng."""
    base = Path((raw or "").replace("\\", "/")).name
    base = _CONTROL_RE.sub("", base).strip()
    base = base[:120].strip()
    return base or "ban-ve"


def detect_kind(name: str, head: bytes) -> tuple[str, str]:
    """Trả về (loại file, đuôi đã chuẩn hóa). Ném 422 nếu đuôi hoặc nội dung không hợp lệ."""
    ext = Path(name).suffix.lower()
    kind = ALLOWED_EXTENSIONS.get(ext)
    if kind is None:
        raise AppError(422, UNSUPPORTED_MSG)
    if not _matches(kind, ext, head):
        if kind == "dxf" and head.startswith(b"AutoCAD Binary DXF"):
            raise AppError(422, "DXF dạng nhị phân chưa được hỗ trợ. Hãy lưu lại file dạng ASCII (AutoCAD: Save As > DXF).")
        if kind == "dxf":
            raise AppError(422, "File DXF không hợp lệ: thiếu phần SECTION/HEADER. "
                                "File có thể bị hỏng hoặc không phải DXF dạng văn bản (ASCII).")
        raise AppError(422, f"Nội dung file không khớp với đuôi {ext}. File có thể bị đổi tên hoặc hỏng.")
    stored_ext = ".jpg" if ext == ".jpeg" else ext
    return kind, stored_ext


def _matches(kind: str, ext: str, head: bytes) -> bool:
    if kind == "dxf":
        # DXF dạng văn bản: có SECTION và phần HEADER (có $ACADVER). Khớp với kiểm tra của dxf_reader.
        window = head[:4096]
        return bool(_DXF_SECTION_RE.search(window)) and (b"$ACADVER" in window or b"HEADER" in window)
    if kind == "dwg":
        return bool(_DWG_RE.match(head[:6]))
    if kind == "pdf":
        return head.startswith(_MAGIC["pdf"])
    if kind == "image":
        if ext == ".png":
            return head.startswith(_MAGIC["image_png"])
        return head.startswith(_MAGIC["image_jpg"])
    return False


def new_file_id() -> str:
    return secrets.token_hex(16)


def is_file_id(value: str) -> bool:
    return bool(FILE_ID_RE.match(value or ""))
