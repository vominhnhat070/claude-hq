"""Hình học và quy ước dùng chung cho DXF và PDF: dịch tầng, tách đoạn tuyến theo tầng, tường có lỗ cửa,
làm sạch chuỗi người dùng nhập. Hàm thuần, không ghi gì."""

from __future__ import annotations

import math
from collections.abc import Mapping

DOOR_WIDTH_FALLBACK = 800.0


def fmt_m(value: float) -> str:
    """Số mét một chữ số thập phân, dấu phẩy (kiểu Việt Nam)."""
    return f"{value:.1f}".replace(".", ",")


def clean(text: str) -> str:
    """Bỏ ký tự điều khiển và ký tự định dạng MTEXT (\\ { }) khỏi chuỗi do người dùng nhập."""
    out = "".join(ch for ch in str(text) if ch.isprintable())
    return out.replace("\\", "/").replace("{", "(").replace("}", ")")


def split_by_floor(run: dict) -> list[list[tuple[str, list[tuple[float, float]]]]]:
    """Tách một tuyến thành các đoạn liên tiếp cùng tầng. Mỗi đoạn là [(mã tầng, [điểm...])], ít nhất 2 điểm."""
    segments: list[tuple[str, list[tuple[float, float]]]] = []
    current: list[tuple[float, float]] = []
    floor_of_seg: str | None = None
    for item in run["polyline_mm"]:
        floor_id = item["floor_id"]
        point = (float(item["point"][0]), float(item["point"][1]))
        if current and floor_id != floor_of_seg:
            if len(current) >= 2:
                segments.append((floor_of_seg, current))
            current = []
        floor_of_seg = floor_id
        current.append(point)
    if len(current) >= 2 and floor_of_seg is not None:
        segments.append((floor_of_seg, current))
    return [[seg] for seg in segments]


def shift(point, offset) -> tuple[float, float]:
    return (point[0] + offset[0], point[1] + offset[1])


def wall_segments(wall: Mapping, gaps: list[tuple[float, float]]) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    """Đoạn tim tường sau khi bỏ các khoảng cửa (gaps là khoảng tính theo mm dọc tường từ p1)."""
    p1, p2 = wall["p1"], wall["p2"]
    length = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
    if length <= 0:
        return []
    ux, uy = (p2[0] - p1[0]) / length, (p2[1] - p1[1]) / length
    cuts = sorted(gaps)
    spans, start = [], 0.0
    for a, b in cuts:
        if a > start:
            spans.append((start, a))
        start = max(start, b)
    if start < length:
        spans.append((start, length))
    return [((p1[0] + ux * a, p1[1] + uy * a), (p1[0] + ux * b, p1[1] + uy * b)) for a, b in spans if b - a > 1.0]


def wall_rect(a, b, thickness: float) -> list[tuple[float, float]]:
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = math.hypot(dx, dy)
    nx, ny = -dy / length * thickness / 2.0, dx / length * thickness / 2.0
    return [(a[0] + nx, a[1] + ny), (b[0] + nx, b[1] + ny), (b[0] - nx, b[1] - ny), (a[0] - nx, a[1] - ny)]


def openings_gaps(floor: Mapping) -> dict[str, list[tuple[float, float]]]:
    """Khoảng lỗ mở trên từng tường: wall_id -> [(từ, đến)] theo mm dọc tường từ p1."""
    gaps: dict[str, list[tuple[float, float]]] = {}
    walls = {w["id"]: w for w in floor.get("walls", [])}
    for op in floor.get("openings", []) or []:
        wall = walls.get(op["wall_id"])
        if wall is None:
            continue
        p1, p2 = wall["p1"], wall["p2"]
        length = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
        if length <= 0:
            continue
        s = ((op["center_mm"][0] - p1[0]) * (p2[0] - p1[0]) + (op["center_mm"][1] - p1[1]) * (p2[1] - p1[1])) / length
        half = float(op.get("width_mm", DOOR_WIDTH_FALLBACK)) / 2.0
        gaps.setdefault(wall["id"], []).append((max(0.0, s - half), min(length, s + half)))
    return gaps
