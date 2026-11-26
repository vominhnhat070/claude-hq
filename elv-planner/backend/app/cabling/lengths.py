"""Công thức chiều dài tuyến cáp. Hàm thuần, đơn vị mm (kết quả m làm tròn lên 0,1 m).

  ngang      = tổng polyline đo trên bản vẽ (mm)
  lên/xuống  = trần -> thiết bị (drop_mm theo loại) + max(0, trần - cao rack) + chênh cao tầng (nếu cáp qua tầng khác)
  dự phòng   = 3000 mm tại rack + 500 mm tại thiết bị
  TỔNG       = (ngang + lên/xuống + dự phòng) x (1 + hao hụt%), làm tròn lên 0,1 m

Hao hụt áp lên TỔNG của cả ba thành phần (không áp lên từng phần). Các thành phần được trả riêng để Excel tính lại.
Mọi số lấy từ app/config/rules.json (mục cable, rack).
"""

from __future__ import annotations

import math

from app.validation import RULES

_CABLE = RULES["cable"]
DROP_MM: dict[str, float] = {k: float(v) for k, v in _CABLE["device_drop_mm"]["value"].items()}
# Khóa trong rules (dome, ap, camera_body) theo mã loại thiết bị của bố trí.
_DROP_KEY = {"camera_dome": "dome", "ap": "ap", "camera_body": "camera_body"}
RACK_SLACK_MM = float(_CABLE["rack_slack_mm"]["value"])
DEVICE_SLACK_MM = float(_CABLE["device_slack_mm"]["value"])
WASTE_PCT = float(_CABLE["waste_pct"]["value"])
DEFAULT_RACK_HEIGHT_MM = float(RULES["rack"]["default_height_mm"]["value"])


def polyline_length_mm(points) -> float:
    """Tổng độ dài đường gấp khúc [(x, y), ...] (mm). Dưới 2 điểm thì bằng 0."""
    total = 0.0
    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        total += math.hypot(x2 - x1, y2 - y1)
    return total


def drop_mm(device_type: str) -> float:
    """Đoạn từ trần xuống thiết bị (mm). Loại không có trong rules thì báo lỗi."""
    key = _DROP_KEY.get(device_type)
    if key is None:
        raise ValueError(f"Không có khoảng xuống trần cho loại thiết bị '{device_type}'.")
    return DROP_MM[key]


def _ceil_tenth_m(total_mm: float) -> float:
    # round(..., 6) để tránh lệch số thực kiểu 27,500000000004 -> 27,6.
    tenths = math.ceil(round(total_mm / 100.0, 6))
    return tenths / 10.0


def recompute_total(horizontal_mm: float, vertical_mm: float, slack_mm: float, waste_pct: float) -> tuple[float, float]:
    """(tổng mm sau hao hụt, tổng m làm tròn lên 0,1 m) từ ba thành phần."""
    total_mm = (horizontal_mm + vertical_mm + slack_mm) * (1.0 + waste_pct / 100.0)
    return total_mm, _ceil_tenth_m(total_mm)


def run_lengths(horizontal_mm: float, device_type: str, ceiling_mm: float, rack_height_mm: float,
                elevation_mm: float = 0.0, waste_pct: float | None = None) -> dict:
    """Ba thành phần và tổng của một tuyến. elevation_mm là chênh cao tầng nếu thiết bị ở tầng khác rack."""
    waste = WASTE_PCT if waste_pct is None else float(waste_pct)
    rack_drop = max(0.0, float(ceiling_mm) - float(rack_height_mm))
    vertical_mm = drop_mm(device_type) + rack_drop + abs(float(elevation_mm))
    slack_mm = RACK_SLACK_MM + DEVICE_SLACK_MM
    total_mm, total_m = recompute_total(float(horizontal_mm), vertical_mm, slack_mm, waste)
    return {
        "horizontal_mm": float(horizontal_mm),
        "vertical_mm": vertical_mm,
        "slack_mm": slack_mm,
        "waste_pct": waste,
        "total_mm": total_mm,
        "total_m": total_m,
    }
