"""Bố trí camera theo quy tắc. Mọi ngưỡng lấy từ rules.json. Kết quả tất định (không ngẫu nhiên).

Thứ tự ưu tiên khi đặt:
1. Lối vào/ra: cửa có phía ngoài là khu ngoài trời hoặc không có phòng (ra ngoài công trình), và cửa chính.
   Camera dome đặt ở góc phòng phía trong, gần cửa nhất, quay vào cửa. Cửa chính ra ngoài có thêm
   camera thân quay ra ngoài.
2. Hành lang: camera thân đặt một đầu, quay dọc theo chiều dài.
3. Khu có tài sản (thu ngân, kho, trưng bày): camera thân ở góc xa cửa nhất, quay về cửa.
4. Phòng chung (phòng khách, bếp, văn phòng...): camera dome ở góc, quay chéo vào tâm phòng.
5. Khu ngoài trời người dùng chọn: camera thân gần công trình nhất, quay ra ngoài.
6. Bổ sung theo mật độ của mức an ninh (giả định) cho đủ số camera trên 100 m².

Ràng buộc cứng: không đặt trong phòng cấm (kiểm tra theo hình học), không trên hoặc trong tường.
"""

from __future__ import annotations

import math

from app.analysis.room_types import OUTDOOR_TYPES
from app.design import geometry as g
from app.design.context import FORBIDDEN_TYPES, WALL_CLEARANCE_MM, Floor, FormCtx, room_label
from app.validation import RULES

_CAM = RULES["camera"]
_P = _CAM["placement"]
CORNER_INSET = float(_P["corner_inset_mm"]["value"])
BODY_INSET = float(_P["body_wall_inset_mm"]["value"])
OUTDOOR_INSET = float(_P["outdoor_inset_mm"]["value"])
DOOR_OUT = float(_P["door_outside_offset_mm"]["value"])
TARGET_ZONE = float(_P["target_zone_mm"]["value"])
SPACING = float(_P["min_device_spacing_mm"]["value"])
GRID = float(_P["coverage_grid_mm"]["value"])
MIN_COVERAGE = float(_P["min_target_coverage_pct"]["value"])
ASSET = frozenset(_CAM["room_roles"]["asset_room_types"]["value"])
CORRIDOR = frozenset(_CAM["room_roles"]["corridor_room_types"]["value"])
DOME_ROOMS = frozenset(_CAM["room_roles"]["dome_room_types"]["value"])
DENSITY: dict = _CAM["density_by_security_level"]["value"]
DOME_FOV = float(_CAM["dome"]["fov_deg"]["value"])
DOME_RANGE_MM = float(_CAM["dome"]["recognition_m"]["value"]["min"]) * 1000.0
BODY_FOV = float(_CAM["body"]["fov_deg"]["value"])
BODY_RANGE_MM = float(_CAM["body"]["range_m"]["value"]["max"]) * 1000.0

LEVEL_LABEL = {"thap": "thấp", "trung_binh": "trung bình", "cao": "cao"}


def _corners(poly: list, inset: float) -> list[tuple[float, float]]:
    """Điểm lùi khỏi từng đỉnh phòng, mỗi trục lùi inset về phía tâm. Thứ tự theo đỉnh, tất định."""
    cx, cy = g.centroid(poly)
    out = []
    for vx, vy in poly:
        x = vx + inset if cx > vx else (vx - inset if cx < vx else vx)
        y = vy + inset if cy > vy else (vy - inset if cy < vy else vy)
        out.append((float(x), float(y)))
    return out


def _grid_in_circle(room: dict, center, radius: float) -> list[tuple[float, float]]:
    pts = []
    steps = int(radius // GRID)
    for i in range(-steps, steps + 1):
        for j in range(-steps, steps + 1):
            p = (center[0] + i * GRID, center[1] + j * GRID)
            if math.hypot(p[0] - center[0], p[1] - center[1]) <= radius and \
               g.point_in_polygon(p, room["polygon"], boundary=False):
                pts.append(p)
    return pts


class _Placer:
    """Giữ danh sách camera đã đặt và kiểm tra từng vị trí trước khi nhận."""

    def __init__(self, floors: list[Floor], fc: FormCtx) -> None:
        self.floors = floors
        self.fc = fc
        self.devices: list[dict] = []
        self.warnings: list[dict] = []

    # --- kiểm tra vị trí ---
    def _taken(self, floor: Floor, p) -> bool:
        return any(
            d["floor_id"] == floor.id and math.hypot(d["x"] - p[0], d["y"] - p[1]) < SPACING
            for d in self.devices
        )

    def _ok(self, floor: Floor, p, room: dict | None) -> bool:
        if floor.forbidden_at(p) is not None:
            return False
        if floor.wall_gap(p) < WALL_CLEARANCE_MM:
            return False
        if self._taken(floor, p):
            return False
        if room is not None:
            return g.point_in_polygon(p, room["polygon"], boundary=False)
        return floor.room_at(p) is not None

    def _add(self, floor: Floor, room: dict | None, dev_type: str, p, heading: float, reason: str) -> None:
        dir_deg = round(heading, 1)
        if dev_type == "camera_dome":
            fov = {"angle_deg": DOME_FOV, "range_mm": DOME_RANGE_MM, "dir_deg": dir_deg}
        else:
            fov = {"angle_deg": BODY_FOV, "range_mm": BODY_RANGE_MM, "dir_deg": dir_deg}
        located = room if room is not None else floor.room_at(p)
        self.devices.append({
            "type": dev_type,
            "floor_id": floor.id,
            "room_id": located["id"] if located else None,
            "room_name": located["name"] if located else None,
            "x": round(float(p[0]), 1),
            "y": round(float(p[1]), 1),
            "direction_deg": dir_deg,
            "reason": reason,
            "fov": fov,
        })

    # --- các kiểu đặt ---
    def dome_in(self, floor: Floor, room: dict, target, reason: str, order=None) -> bool:
        cands = _corners(room["polygon"], CORNER_INSET)
        if order is not None:
            cands.sort(key=lambda p: order(p))
        cands.append(g.interior_point(room["polygon"]))
        for p in cands:
            if self._ok(floor, p, room):
                self._add(floor, room, "camera_dome", p, g.heading(p, target), reason)
                return True
        return False

    def body_in(self, floor: Floor, room: dict, target, reason: str, order=None) -> bool:
        cands = _corners(room["polygon"], BODY_INSET)
        if order is not None:
            cands.sort(key=lambda p: order(p))
        cands.append(g.interior_point(room["polygon"]))
        for p in cands:
            if self._ok(floor, p, room):
                self._add(floor, room, "camera_body", p, g.heading(p, target), reason)
                return True
        return False

    def corridor(self, floor: Floor, room: dict) -> bool:
        xs = [p[0] for p in room["polygon"]]
        ys = [p[1] for p in room["polygon"]]
        width, height = max(xs) - min(xs), max(ys) - min(ys)
        ax, ay = (1.0, 0.0) if width >= height else (0.0, 1.0)
        length = width if ax else height
        cx, cy = g.centroid(room["polygon"])
        half = length / 2.0 - BODY_INSET
        options = [
            ((cx - ax * half, cy - ay * half), (ax, ay)),
            ((cx + ax * half, cy + ay * half), (-ax, -ay)),
            ((cx, cy), (ax, ay)),
        ]
        for (px, py), (dx, dy) in options:
            p = (px, py)
            if self._ok(floor, p, room):
                target = (px + dx * 1000.0, py + dy * 1000.0)
                self._add(floor, room, "camera_body", p, g.heading(p, target),
                          f"Hành lang {room['name']}: camera thân dọc theo chiều dài, quan sát cả hành lang.")
                return True
        return False


def _doors(floor: Floor):
    """Các cửa đi trên tầng, kèm phòng ở hai phía của cửa (None nếu không có phòng)."""
    walls = {w["id"]: w for w in floor.walls}
    for op in floor.openings:
        if op.get("kind") != "cua_di":
            continue
        wall = walls.get(op["wall_id"])
        if wall is None:
            continue
        (x1, y1), (x2, y2) = wall["p1"], wall["p2"]
        length = math.hypot(x2 - x1, y2 - y1)
        if length == 0:
            continue
        cx, cy = op["center_mm"]
        nx, ny = -(y2 - y1) / length, (x2 - x1) / length
        s = wall["thickness_mm"] / 2.0 + BODY_INSET
        side_a = (cx + nx * s, cy + ny * s)
        side_b = (cx - nx * s, cy - ny * s)
        yield op, (cx, cy), (side_a, floor.room_at(side_a)), (side_b, floor.room_at(side_b))


def _indoor_ok(room: dict | None) -> bool:
    return room is not None and room["type"] not in OUTDOOR_TYPES and room["type"] not in FORBIDDEN_TYPES


def _entrances(placer: _Placer, floor: Floor, min_per_entrance: int) -> None:
    for op, center, side_a, side_b in _doors(floor):
        (pa, ra), (pb, rb) = side_a, side_b
        if _indoor_ok(ra):
            inside, inside_pt, outside, outside_pt = ra, pa, rb, pb
        elif _indoor_ok(rb):
            inside, inside_pt, outside, outside_pt = rb, pb, ra, pa
        else:
            continue
        is_main = op.get("role") == "chinh"
        exterior = outside is None or outside["type"] in OUTDOOR_TYPES
        if not (is_main or exterior):
            continue
        label = "cửa chính" if is_main else "cửa phụ"
        ref = f"{label} {op['id']}"
        for _ in range(max(1, min_per_entrance)):
            placer.dome_in(
                floor, inside, center,
                f"Hướng về {ref} ở {inside['name']}: góc phòng gần cửa, quay vào cửa.",
                order=lambda p, c=center: math.hypot(p[0] - c[0], p[1] - c[1]),
            )
        if outside is not None and outside["type"] in OUTDOOR_TYPES and is_main:
            ox, oy = outside_pt[0] - inside_pt[0], outside_pt[1] - inside_pt[1]
            norm = math.hypot(ox, oy) or 1.0
            p = (center[0] + ox / norm * DOOR_OUT, center[1] + oy / norm * DOOR_OUT)
            if g.point_in_polygon(p, outside["polygon"], boundary=False) and placer._ok(floor, p, outside):
                placer._add(floor, outside, "camera_body", p, g.heading(center, p),
                            f"Ngoài {ref}: camera thân quay ra ngoài, theo dõi lối vào.")


def _asset_target(floor: Floor, room: dict) -> tuple[float, float]:
    for op, center, side_a, side_b in _doors(floor):
        if (side_a[1] is not None and side_a[1]["id"] == room["id"]) or \
           (side_b[1] is not None and side_b[1]["id"] == room["id"]):
            return center
    return g.centroid(room["polygon"])


def _targets_coverage(placer: _Placer, floor: Floor, cams: list[dict]) -> None:
    """Báo cáo phần trăm phủ của lối vào chính và hành lang. Dưới ngưỡng thì có cảnh báo."""
    views = [
        {"apex": (d["x"], d["y"]), "dir_deg": d["fov"]["dir_deg"], "fov_deg": d["fov"]["angle_deg"],
         "range_mm": d["fov"]["range_mm"]}
        for d in cams if d["floor_id"] == floor.id
    ]
    for op, center, side_a, side_b in _doors(floor):
        if op.get("role") != "chinh":
            continue
        room = side_a[1] if _indoor_ok(side_a[1]) else side_b[1]
        if room is None or not _indoor_ok(room):
            continue
        targets = _grid_in_circle(room, center, TARGET_ZONE)
        percent = g.coverage_percent(targets, views, floor.walls)
        if percent < MIN_COVERAGE:
            placer.warnings.append({
                "code": "cua_chinh_phu_thap",
                "message": f"Cửa chính {op['id']} chỉ được camera phủ {percent:.0f}% vùng gần cửa.",
                "severity": "warning", "ref": op["id"],
            })
    for room in floor.rooms:
        if room["type"] not in CORRIDOR:
            continue
        targets = [p for p in g.grid_points(room["polygon"], GRID)]
        percent = g.coverage_percent(targets, views, floor.walls)
        if percent < MIN_COVERAGE:
            placer.warnings.append({
                "code": "hanh_lang_phu_thap",
                "message": f"Hành lang {room['name']} chỉ được camera phủ {percent:.0f}%.",
                "severity": "warning", "ref": room["id"],
            })


def _place_floor(placer: _Placer, floor: Floor, min_per_entrance: int) -> None:
    _entrances(placer, floor, min_per_entrance)
    for room in floor.indoor_rooms():
        if room["type"] in CORRIDOR:
            if not placer.corridor(floor, room):
                placer.warnings.append({"code": "camera_khong_dat_duoc",
                                        "message": f"Không tìm được vị trí camera cho hành lang {room['name']}.",
                                        "severity": "info", "ref": room["id"]})
    for room in floor.indoor_rooms():
        if room["type"] in ASSET and room["type"] not in FORBIDDEN_TYPES:
            target = _asset_target(floor, room)
            placer.body_in(floor, room, target,
                           f"{room_label(room['type'])} {room['name']}: khu có tài sản, camera thân ở góc xa cửa, nhìn về cửa.",
                           order=lambda p, t=target: -math.hypot(p[0] - t[0], p[1] - t[1]))
    for room in floor.indoor_rooms():
        if room["type"] in DOME_ROOMS and room["type"] not in ASSET and room["type"] not in CORRIDOR:
            target = g.centroid(room["polygon"])
            placer.dome_in(floor, room, target,
                           f"{room['name']}: camera dome ở góc phòng, quay chéo vào tâm phòng.")


def _outdoor_areas(placer: _Placer, floors: list[Floor], n_per_area: int) -> None:
    indoor_centres = []
    for fl in floors:
        for r in fl.indoor_rooms():
            indoor_centres.append((g.centroid(r["polygon"]), g.area_m2(r["polygon"])))
    if not indoor_centres:
        return
    total = sum(a for _, a in indoor_centres)
    anchor = (sum(c[0] * a for c, a in indoor_centres) / total, sum(c[1] * a for c, a in indoor_centres) / total)

    for area in placer.fc.outdoor_areas:
        found = _find_room(floors, area.get("room_id"))
        name = area.get("name", "Khu ngoài trời")
        if found is None:
            placer.warnings.append({
                "code": "khu_ngoai_troi_khong_tim_thay",
                "message": f"Khu quan sát '{name}' không có trên mặt bằng, bỏ qua.",
                "severity": "info", "ref": area.get("room_id"),
            })
            continue
        floor, room = found
        poly = room["polygon"]
        c = g.centroid(poly)
        candidates = []
        for i in range(len(poly)):
            a, b = poly[i], poly[(i + 1) % len(poly)]
            m = ((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0)
            ix, iy = c[0] - m[0], c[1] - m[1]
            norm = math.hypot(ix, iy) or 1.0
            p = (m[0] + ix / norm * OUTDOOR_INSET, m[1] + iy / norm * OUTDOOR_INSET)
            if g.point_in_polygon(p, poly, boundary=False) and placer._ok(floor, p, room):
                candidates.append(p)
        if not candidates:
            placer.warnings.append({
                "code": "khu_ngoai_troi_khong_dat_duoc",
                "message": f"Không tìm được vị trí camera cho khu '{name}'.",
                "severity": "warning", "ref": room["id"],
            })
            continue
        first = min(candidates, key=lambda p: (math.hypot(p[0] - anchor[0], p[1] - anchor[1]), p))
        placer._add(floor, room, "camera_body", first, g.heading(anchor, first),
                    f"{name}: camera thân ngoài trời, quay ra ngoài khỏi công trình, nhìn cổng và sân.")
        for _ in range(n_per_area - 1):
            free = [p for p in candidates if not placer._taken(floor, p)]
            if not free:
                break
            extra = max(free, key=lambda p: (_nearest_on_floor(placer, floor, p), p))
            placer._add(floor, room, "camera_body", extra, g.heading(extra, c),
                        f"{name}: camera bổ sung theo mức an ninh, quan sát khu ngoài trời.")


def _nearest_on_floor(placer: _Placer, floor: Floor, p) -> float:
    """Khoảng cách từ p đến camera gần nhất trên cùng tầng (vô cực nếu chưa có)."""
    dists = [math.hypot(p[0] - d["x"], p[1] - d["y"]) for d in placer.devices if d["floor_id"] == floor.id]
    return min(dists) if dists else math.inf


def _find_room(floors: list[Floor], room_id):
    if room_id is None:
        return None
    for fl in floors:
        room = fl.room(room_id)
        if room is not None:
            return fl, room
    return None


def _top_up(placer: _Placer, floors: list[Floor], level: str) -> None:
    """Thêm camera dome cho đủ mật độ (giả định) trên 100 m² diện tích không cấm."""
    rate = float(DENSITY[level]["cameras_per_100m2"])
    eff_area = sum(r["area_m2"] for fl in floors for r in fl.indoor_rooms() if r["type"] not in FORBIDDEN_TYPES)
    target = math.ceil(eff_area * rate / 100.0)
    rooms = sorted(
        [(fl, r) for fl in floors for r in fl.indoor_rooms() if r["type"] not in FORBIDDEN_TYPES],
        key=lambda item: (-item[1]["area_m2"], item[1]["id"]),
    )
    while sum(1 for d in placer.devices if d["type"] in ("camera_dome", "camera_body")) < target:
        progressed = False
        for fl, room in rooms:
            if sum(1 for d in placer.devices if d["type"] in ("camera_dome", "camera_body")) >= target:
                break
            before = len(placer.devices)
            placer.dome_in(fl, room, g.centroid(room["polygon"]),
                           f"Bổ sung theo mật độ camera mức {LEVEL_LABEL[level]} (giả định): quay chéo vào tâm {room['name']}.")
            progressed = progressed or len(placer.devices) > before
        if not progressed:
            break


def plan_cameras(floors: list[Floor], fc: FormCtx) -> tuple[list[dict], list[dict]]:
    """Camera cho cả công trình. Trả về (thiết bị chưa có mã, cảnh báo)."""
    placer = _Placer(floors, fc)
    level = fc.security_level
    min_per_entrance = int(DENSITY[level]["min_per_entrance"])
    for floor in floors:
        _place_floor(placer, floor, min_per_entrance)
    _outdoor_areas(placer, floors, max(1, min_per_entrance))
    _top_up(placer, floors, level)
    for floor in floors:
        _targets_coverage(placer, floor, placer.devices)
    return placer.devices, placer.warnings
