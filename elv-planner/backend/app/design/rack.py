"""Rack: vị trí do người dùng chỉ định, hoặc đề xuất có tổng chiều dài dây ngắn nhất.

Ước lượng chiều dài dây: Manhattan trên mặt bằng. Giữa hai tầng: nếu có trục đứng (risers) nối cả hai tầng thì
cáp đi qua trục (min theo các trục), không có thì đi thẳng. Cộng chênh cao cao độ sàn.
Ứng viên: điểm lưới trong các phòng ưu tiên (kho, kỹ thuật, cầu thang) và ô rack_candidates của plan.
Chọn tầng: mặc định tầng thấp nhất, trừ khi tầng khác tiết kiệm dây hơn ngưỡng floor_tolerance_pct.
"""

from __future__ import annotations

from app.analysis.room_types import OUTDOOR_TYPES
from app.design import geometry as g
from app.design.context import WALL_CLEARANCE_MM, Floor, FormCtx, floor_by_id
from app.validation import RULES

_R = RULES["rack"]
PREFERRED = frozenset(_R["preferred_room_types"]["value"])
EXCLUDED = frozenset(_R["excluded_room_types"]["value"])
TOLERANCE_PCT = float(_R["floor_tolerance_pct"]["value"])
GRID_MM = float(_R["grid_step_mm"]["value"])


def _manhattan(a, b) -> float:
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def _riser_centres(floors: list[Floor]) -> list[tuple[set, dict[str, tuple[float, float]]]]:
    """(các tầng trục xuyên qua, tâm trục theo từng tầng). Cùng mã trục khai báo ở nhiều tầng với vị trí riêng
    (mặt bằng các tầng vẽ cạnh nhau nên tọa độ lệch nhau); tầng không khai báo riêng dùng tâm của tầng khai báo đầu."""
    own: dict[str, dict[str, tuple[float, float]]] = {}
    through: dict[str, set] = {}
    for fl in floors:
        for riser in fl.risers:
            x, y = riser["position_mm"]
            w, d = riser["size_mm"]
            own.setdefault(riser["id"], {})[fl.id] = (x + w / 2.0, y + d / 2.0)
            through[riser["id"]] = set(riser["through_floor_ids"])
    out = []
    for rid, floors_through in through.items():
        fallback = next(iter(own[rid].values()))
        out.append((floors_through, {t: own[rid].get(t, fallback) for t in floors_through}))
    return out


def route_length_mm(fa: str, pa, fb: str, pb, floors: list[Floor]) -> float:
    """Chiều dài dây ước tính giữa hai điểm (có thể khác tầng)."""
    if fa == fb:
        return _manhattan(pa, pb)
    elev = {f.id: f.elevation_mm for f in floors}
    dz = abs(elev.get(fa, 0.0) - elev.get(fb, 0.0))
    vias = [
        _manhattan(pa, centres[fa]) + _manhattan(centres[fb], pb)
        for through, centres in _riser_centres(floors)
        if fa in through and fb in through
    ]
    horizontal = min(vias) if vias else _manhattan(pa, pb)
    return horizontal + dz


def _manual(floors: list[Floor], loc: dict | None):
    """Vị trí rack người dùng chỉ định. None nếu không dùng được."""
    if not loc:
        return None
    floor = floor_by_id(floors, loc.get("floor_id") or "")
    if floor is None:
        return None
    room = floor.room(loc.get("room_id"))
    position = loc.get("position_mm")
    if room is not None:
        if position is not None and g.point_in_polygon(position, room["polygon"], boundary=False) \
                and floor.wall_gap(position) >= WALL_CLEARANCE_MM:
            p = (float(position[0]), float(position[1]))
        else:
            p = g.interior_point(room["polygon"])
        return _result(floor, room, p, f"Người dùng chỉ định: {room['name']}, tầng {floor.name}.")
    if position is not None:
        room = floor.room_at(position)
        if room is not None and room["type"] not in OUTDOOR_TYPES:
            return _result(floor, room, (float(position[0]), float(position[1])),
                           f"Người dùng chỉ định vị trí trên tầng {floor.name}.")
    return None


def _result(floor: Floor, room: dict, p, reason: str) -> dict:
    return {"floor_id": floor.id, "room_id": room["id"], "room_name": room["name"],
            "x": round(float(p[0]), 1), "y": round(float(p[1]), 1), "reason": reason,
            "length_mm": 0.0, "preferred": room["type"] in PREFERRED}


def _candidates(floors: list[Floor]) -> list[tuple[Floor, tuple[float, float], dict]]:
    out = []
    for fl in floors:
        for room in fl.rooms:
            if room["type"] in OUTDOOR_TYPES or room["type"] in EXCLUDED:
                continue
            if room["type"] not in PREFERRED:
                continue
            for p in g.grid_points(room["polygon"], GRID_MM):
                if fl.wall_gap(p) >= WALL_CLEARANCE_MM:
                    out.append((fl, p, room))
        for rc in fl.rack_candidates:
            p = (float(rc["position_mm"][0]), float(rc["position_mm"][1]))
            room = fl.room_at(p)
            # Gợi ý rack của mặt bằng chỉ được dùng khi nằm trong khu ưu tiên (kho, kỹ thuật, cầu thang).
            if room is not None and room["type"] in PREFERRED and fl.wall_gap(p) >= WALL_CLEARANCE_MM:
                out.append((fl, p, room))
    if out:
        return out
    # Không có khu ưu tiên: dùng mọi phòng trong nhà, không kể phòng loại trừ.
    for fl in floors:
        for room in fl.indoor_rooms():
            if room["type"] in EXCLUDED:
                continue
            for p in g.grid_points(room["polygon"], GRID_MM):
                if fl.wall_gap(p) >= WALL_CLEARANCE_MM:
                    out.append((fl, p, room))
    return out


def _cost(fl: Floor, p, devices: list[dict], floors: list[Floor]) -> float:
    return sum(route_length_mm(fl.id, p, d["floor_id"], (d["x"], d["y"]), floors) for d in devices)


def plan_rack(floors: list[Floor], devices: list[dict], fc: FormCtx) -> dict | None:
    """Vị trí rack. devices là camera và AP (chưa có rack). None nếu không tìm được vị trí nào."""
    manual = _manual(floors, fc.rack_location)
    if manual is not None:
        manual["length_mm"] = sum(
            route_length_mm(manual["floor_id"], (manual["x"], manual["y"]), d["floor_id"], (d["x"], d["y"]), floors)
            for d in devices
        )
        return manual

    cands = _candidates(floors)
    if not cands:
        return None
    best_per_floor: dict[str, tuple[float, tuple, Floor, dict, bool]] = {}
    for fl, p, room in cands:
        cost = _cost(fl, p, devices, floors)
        key = (cost, p[0], p[1])
        current = best_per_floor.get(fl.id)
        if current is None or key < (current[0], current[1][0], current[1][1]):
            best_per_floor[fl.id] = (cost, p, fl, room, room["type"] in PREFERRED)

    ordered = sorted(floors, key=lambda f: (f.elevation_mm, floors.index(f)))
    options = [best_per_floor[f.id] for f in ordered if f.id in best_per_floor]
    lowest = options[0]
    overall = min(options, key=lambda o: (o[0], o[2].elevation_mm))
    chosen = lowest if lowest[0] <= overall[0] * (1 + TOLERANCE_PCT / 100.0) + 1e-6 else overall

    cost, p, fl, room, preferred = chosen
    if chosen is lowest:
        floor_note = "Đặt ở tầng thấp nhất (mặc định)."
    else:
        floor_note = (f"Chọn tầng {fl.name} vì tiết kiệm dây hơn {TOLERANCE_PCT:.0f}% so với tầng thấp nhất "
                      "(có trục đứng nối tầng).")
    why = ("thuộc khu ưu tiên (kho, hốc kỹ thuật, gầm cầu thang)" if preferred
           else "không có khu ưu tiên, chọn vị trí giữa mặt bằng")
    reason = (f"{room['name']}, tầng {fl.name}: {why}. Tổng chiều dài dây ước tính "
              f"{cost / 1000.0:.0f} m, thấp nhất trong các ứng viên. {floor_note}")
    result = _result(fl, room, p, reason)
    result["length_mm"] = cost
    return result


def tia_too_long(floor_rack: tuple, device_xy: tuple, device_floor: str, floors: list[Floor],
                 limit_mm: float) -> float | None:
    """Chiều dài tuyến nếu vượt limit_mm, ngược lại None."""
    length = route_length_mm(floor_rack[0], floor_rack[1], device_floor, device_xy, floors)
    return length if length > limit_mm else None

