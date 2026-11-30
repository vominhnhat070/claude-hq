"""Tường AEC (AecDbWall của AutoCAD Architecture) đã được đọc ra thành khung bao.

File DXF không ghi loại tường này nên bộ đọc DXF không thấy. Công cụ `tools/read_autocad_walls.py` đọc chúng từ bản vẽ
đang mở trong AutoCAD (khung bao của từng tường, đã đổi sang tọa độ thật) và ghi ra JSON. Module này làm sạch các khung
bao đó để bộ đọc dùng như tường: bỏ khung trùng (một block bị chèn chồng hai lần), bỏ khung quá dày (tường xiên hoặc
cong có khung bao phình ra, không đáng tin) hoặc quá mỏng.
"""

from __future__ import annotations

from collections.abc import Iterable

MAX_WALL_THICKNESS_MM = 600.0  # khung dày hơn: tường xiên/cong, khung bao không còn là hình tường (giả định)
MIN_WALL_THICKNESS_MM = 20.0  # mỏng hơn: nét, không phải tường


def clean_boxes(boxes: Iterable) -> tuple[list[tuple[float, float, float, float]], int]:
    """Trả (các khung hợp lệ đã bỏ trùng, số khung bị bỏ vì sai dạng hoặc dày bất thường).

    Mỗi khung là (x0, y0, x1, y1) theo mm. Khung trùng hoàn toàn không tính là bị bỏ.
    """
    seen: set[tuple[int, int, int, int]] = set()
    rects: list[tuple[float, float, float, float]] = []
    skipped = 0
    for box in boxes:
        try:
            x0, y0, x1, y1 = (float(v) for v in box)
        except (TypeError, ValueError):
            skipped += 1
            continue
        x0, x1 = sorted((x0, x1))
        y0, y1 = sorted((y0, y1))
        thin = min(x1 - x0, y1 - y0)
        if not MIN_WALL_THICKNESS_MM <= thin <= MAX_WALL_THICKNESS_MM:
            skipped += 1
            continue
        key = (round(x0), round(y0), round(x1), round(y1))
        if key in seen:
            continue
        seen.add(key)
        rects.append((x0, y0, x1, y1))
    return rects, skipped
