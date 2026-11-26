"""Kiểm tra logic mặt bằng: tường chưa khép phòng, cửa không nằm trên tường, diện tích lệch.

Trả về {valid, errors, warnings}. Lỗi schema là error (không đúng cấu trúc), còn các kiểm tra logic
là warning (người dùng sửa được). Chỉ đọc, không ghi gì.

Gia cố: kiểm tra cạnh phòng dùng chỉ mục không gian của tường (không quét mọi tường cho mọi cạnh),
và số cảnh báo trả về bị giới hạn (xem app.analysis.limits.cap_warnings).
"""

from __future__ import annotations

import math
from collections import defaultdict

from app.analysis.limits import cap_warnings
from app.analysis.room_types import OUTDOOR_TYPES
from app.errors import AppError
from app.validation import validate_plan

EDGE_MIN_MM = 300.0
AREA_TOLERANCE = 0.05
_CELL_MM = 1000.0
_WALL_REACH_MM = 500.0  # lớn hơn tol tối đa của tường (600/2 + 150 = 450)


def _warn(code: str, message: str, severity: str, ref: str | None) -> dict:
    return {"code": code, "message": message, "severity": severity, "ref": ref}


def check_plan(plan: dict) -> dict:
    errors: list[dict] = []
    warnings: list[dict] = []
    try:
        validate_plan(plan)
    except AppError as exc:
        errors.append(_warn("schema", exc.message, "error", None))
        return {"valid": False, "errors": errors, "warnings": warnings}

    for floor in plan["floors"]:
        _check_floor(floor, warnings)
    return {"valid": not errors, "errors": errors, "warnings": cap_warnings(warnings)}


def _check_floor(floor: dict, warnings: list[dict]) -> None:
    walls = {w["id"]: w for w in floor["walls"]}
    index = _WallIndex(floor["walls"])
    for room in floor["rooms"]:
        if room["type"] in OUTDOOR_TYPES:
            continue
        for a, b in _edges(room["polygon"]):
            if math.dist(a, b) < EDGE_MIN_MM:
                continue
            if not _edge_on_wall(a, b, index):
                warnings.append(_warn(
                    "tuong_chua_khep",
                    f"Phòng '{room['name']}' có một cạnh không có tường đỡ: tường chưa khép phòng.",
                    "warning", room["id"]))
                break

    for opening in floor.get("openings", []):
        wall = walls.get(opening["wall_id"])
        if wall is None:
            warnings.append(_warn("cua_khong_co_tuong",
                                  f"Cửa '{opening['id']}' tham chiếu tường không tồn tại.",
                                  "error", opening["id"]))
            continue
        dist = _dist_to_segment(opening["center_mm"], wall["p1"], wall["p2"])
        if dist > wall["thickness_mm"] / 2 + 50:
            warnings.append(_warn("cua_ngoai_tuong",
                                  f"Cửa '{opening['id']}' nằm lệch khỏi tường {wall['id']}.",
                                  "warning", opening["id"]))

    for room in floor["rooms"]:
        calc = _shoelace(room["polygon"]) / 1e6
        if calc <= 0:
            continue
        if abs(room["area_m2"] - calc) / calc > AREA_TOLERANCE:
            warnings.append(_warn(
                "dien_tich_lech",
                f"Phòng '{room['name']}': diện tích ghi {room['area_m2']} m² lệch với hình vẽ {calc:.2f} m².",
                "warning", room["id"]))


class _WallIndex:
    """Lưới không gian cho tường: mỗi tường gắn vào các ô phủ bbox mở rộng. Truy vấn theo trung điểm cạnh."""

    def __init__(self, walls: list[dict]) -> None:
        self.walls = walls
        self.cells: dict[tuple[int, int], list[int]] = defaultdict(list)
        for pos, w in enumerate(walls):
            (ax, ay), (bx, by) = w["p1"], w["p2"]
            x0, x1 = min(ax, bx) - _WALL_REACH_MM, max(ax, bx) + _WALL_REACH_MM
            y0, y1 = min(ay, by) - _WALL_REACH_MM, max(ay, by) + _WALL_REACH_MM
            for i in range(math.floor(x0 / _CELL_MM), math.floor(x1 / _CELL_MM) + 1):
                for j in range(math.floor(y0 / _CELL_MM), math.floor(y1 / _CELL_MM) + 1):
                    self.cells[(i, j)].append(pos)

    def near(self, point) -> list[dict]:
        key = (math.floor(point[0] / _CELL_MM), math.floor(point[1] / _CELL_MM))
        return [self.walls[pos] for pos in self.cells.get(key, ())]


def _edges(poly):
    return [(poly[i], poly[(i + 1) % len(poly)]) for i in range(len(poly))]


def _edge_on_wall(a, b, index: _WallIndex) -> bool:
    mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
    for w in index.near(mid):
        p1, p2 = w["p1"], w["p2"]
        tol = w["thickness_mm"] / 2 + 150
        if _is_parallel(a, b, p1, p2) and _dist_to_segment(mid, p1, p2) <= tol:
            return True
    return False


def _is_parallel(a, b, p1, p2) -> bool:
    horiz_edge = abs(a[1] - b[1]) < 1.0
    horiz_wall = abs(p1[1] - p2[1]) < 1.0
    vert_edge = abs(a[0] - b[0]) < 1.0
    vert_wall = abs(p1[0] - p2[0]) < 1.0
    return (horiz_edge and horiz_wall) or (vert_edge and vert_wall)


def _dist_to_segment(p, a, b) -> float:
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    if L2 == 0:
        return math.dist(p, a)
    t = max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / L2))
    return math.dist(p, (ax + t * dx, ay + t * dy))


def _shoelace(poly) -> float:
    s = 0.0
    for i in range(len(poly)):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % len(poly)]
        s += x1 * y2 - x2 * y1
    return abs(s) / 2.0
