"""Giới hạn chung cho dữ liệu mặt bằng và cảnh báo. Con số phải khớp plan.schema.json (test kiểm tra)."""

from __future__ import annotations

MAX_WALLS = 5000
MAX_ROOMS = 1000
MAX_OPENINGS = 5000
MAX_DIMENSIONS = 5000
MAX_STAIRS = 200
MAX_RISERS = 200
MAX_RACKS = 200
MAX_FLOORS = 50
MAX_POLYGON_POINTS = 500
MAX_NAME_LENGTH = 200

MAX_WARNINGS = 200
CAP_CODE = "con_canh_bao"


def cap_warnings(warnings: list[dict]) -> list[dict]:
    """Giữ tối đa MAX_WARNINGS cảnh báo. Phần bị bỏ được tóm lại trong một cảnh báo cuối."""
    if len(warnings) <= MAX_WARNINGS:
        return warnings
    kept = warnings[: MAX_WARNINGS - 1]
    hidden = len(warnings) - len(kept)
    kept.append({
        "code": CAP_CODE,
        "message": f"Còn {hidden} cảnh báo khác, không hiển thị hết.",
        "severity": "info",
        "ref": None,
    })
    return kept
