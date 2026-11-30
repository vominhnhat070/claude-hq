"""Phân loại loại phòng theo từ khóa tiếng Việt. Không phân biệt dấu và chữ hoa thường.

Mã loại trùng với plan.schema.json (roomType). Thứ tự quan trọng: từ khóa cụ thể đứng trước.
"""

from __future__ import annotations

import re
import unicodedata

# (từ khóa đã bỏ dấu, mã loại). Từ khóa khớp theo "chứa", viết thường, không dấu.
_KEYWORDS: tuple[tuple[str, str], ...] = (
    ("thay do", "phong_thay_do"),
    ("van phong", "van_phong"),
    ("phong hop", "phong_hop"),
    ("hop ", "phong_hop"),
    ("phong ngu", "phong_ngu"),
    ("ngu", "phong_ngu"),
    ("wc", "wc"),
    ("ve sinh", "wc"),
    ("toilet", "wc"),
    ("nha tam", "wc"),
    ("bep", "bep"),
    ("khach", "phong_khach"),
    ("thu ngan", "thu_ngan"),
    ("trung bay", "trung_bay"),
    ("le tan", "thu_ngan"),
    ("tu van", "van_phong"),
    ("lam viec", "van_phong"),
    ("giam doc", "van_phong"),
    ("dao tao", "phong_hop"),
    ("hanh lan", "hanh_lang"),  # gồm cả "hành lang" và bản vẽ gõ thiếu chữ g
    ("sanh", "hanh_lang"),
    ("ky thuat", "ky_thuat"),
    ("cau thang", "cau_thang"),
    ("kho", "kho"),
    ("cong", "cong_san"),
    ("san ", "cong_san"),
    ("ngoai troi", "ngoai_troi"),
)

# Loại phòng ngoài trời. Dùng chung cho AI và DXF: phòng có loại này được miễn kiểm tra khép tường,
# nên chỉ được gán khi hình học thật sự là ngoài trời (lớp sân, đa giác sân). Xem plan_check.py.
OUTDOOR_TYPES = frozenset({"cong_san", "ngoai_troi"})

# Ký tự điều khiển (C0, DEL, C1), định dạng hai chiều (bidi) và ký tự vô hình có thể che tên thật.
_UNSAFE_LABEL_RE = re.compile(
    "[\x00-\x1f\x7f-\x9f"
    "؜​-‏‪-‮⁠-⁤⁦-⁩﻿]"
)
_SPACE_RE = re.compile(r"\s+")


def clean_label(text: str, limit: int = 200) -> str:
    """Tên hiển thị an toàn: bỏ ký tự điều khiển và bidi, gom khoảng trắng, cắt độ dài. Có thể trả chuỗi rỗng."""
    stripped = _UNSAFE_LABEL_RE.sub("", str(text or ""))
    return _SPACE_RE.sub(" ", stripped).strip()[:limit].strip()


_AREA_RE = re.compile(r"^\s*\d+([.,]\d+)?\s*m\s*[²2]\s*$", re.IGNORECASE)
_ROOM_MARKERS = ("phong", "kho", "wc", "bep", "khach", "ngu", "hanh lan", "toilet", "thu ngan",
                 "trung bay", "ky thuat", "cau thang", "van phong", "ve sinh", "cong", "san ",
                 "sanh", "le tan", "tu van")


def fold(text: str) -> str:
    """Bỏ dấu tiếng Việt, đổi đ thành d, viết thường, gom khoảng trắng."""
    decomposed = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", " ", stripped.lower()).strip()


def classify_room_name(name: str) -> str:
    """Mã loại phòng cho tên đã cho. Không khớp từ khóa nào thì trả "khac"."""
    folded = " " + fold(name) + " "
    for keyword, code in _KEYWORDS:
        if keyword in folded:
            return code
    return "khac"


def is_area_label(text: str) -> bool:
    """Nhãn diện tích kiểu '16,0 m²'. Không phải tên phòng."""
    return bool(_AREA_RE.match(text or ""))


_NOT_ROOM_PHRASES = (" mat bang ", " den ", " chum ", " tran ", " cong trinh ", " ghi chu ", " ban ve ", " ty le ")


def is_room_label(text: str) -> bool:
    """Chuỗi có thể là tên phòng: có từ khóa phòng, không phải nhãn diện tích/số đo và không phải chú thích
    bản vẽ (tên hình, ghi chú đèn, trần...) dù có chứa từ như "bếp" hay "phòng khách"."""
    if not text or not text.strip() or is_area_label(text):
        return False
    folded = " " + fold(text) + " "
    if any(phrase in folded for phrase in _NOT_ROOM_PHRASES):
        return False
    return any(marker in folded for marker in _ROOM_MARKERS)
