"""Wifi: AP theo diện tích và số người, phòng kín mỗi phòng một AP, suy hao qua tường, bổ sung AP cho vùng chưa phủ.

- Khu mở: số AP = max(diện tích / sqm_min, số người / users_min), làm tròn lên, tối thiểu 1.
  Vị trí chọn bằng phân bố điểm xa nhất (deterministic).
- Phòng kín (họp, văn phòng): đúng 1 AP ở giữa phòng, gắn trần. Không đặt AP bổ sung trong phòng kín.
- Bước bổ sung (tham lam, tất định): khi tỉ lệ phủ dưới coverage_target_pct, thêm AP ở trần khu mở
  sao cho số điểm mới phủ được nhiều nhất. Dừng khi đạt ngưỡng, hết ứng viên, hoặc chạm max_ap_per_floor.
  Khoảng cách giữa hai AP không nhỏ hơn min_ap_gap_m. Khi còn phòng ngủ chưa phủ, ưu tiên ứng viên
  đặt ở hành lang.
- Bán kính hiệu dụng qua tường: R x 10^(-suy_hao_dB / (10 x số_mũ)). Suy hao lấy từ rules.json theo vật liệu.
- Nhiều tầng: mỗi tầng tính riêng, số người chia theo tỉ lệ diện tích khu mở của tầng.
"""

from __future__ import annotations

import math
from collections import Counter

from app.analysis.room_types import OUTDOOR_TYPES
from app.design import geometry as g
from app.design.context import WALL_CLEARANCE_MM, Floor
from app.validation import RULES

_W = RULES["wifi"]
RADIUS_MM = float(_W["coverage_radius_m"]["value"]["min"]) * 1000.0
SQM_MIN = float(_W["open_area"]["sqm_per_ap"]["value"]["min"])
USERS_MIN = float(_W["open_area"]["users_per_ap"]["value"]["min"])
ATTEN_DB: dict[str, float] = {k: float(v) for k, v in _W["wall_attenuation_db"]["value"].items()}
EXPONENT = float(_W["path_loss_exponent"]["value"])
GRID_MM = float(_W["coverage_grid_mm"]["value"])
CLOSED = frozenset(_W["closed_room_types"]["value"])
EXCLUDED = frozenset(_W["excluded_room_types"]["value"])
PEOPLE_PER_100M2 = float(_W["assumed_people_per_100m2"]["value"])
UNCOVERED_WARN_PCT = float(_W["uncovered_warn_pct"]["value"])
COVERAGE_TARGET_PCT = float(_W["coverage_target_pct"]["value"])
MAX_AP_PER_FLOOR = int(_W["max_ap_per_floor"]["value"])
CANDIDATE_GRID_MM = float(_W["candidate_grid_mm"]["value"])
MIN_GAP_MM = float(_W["min_ap_gap_m"]["value"]) * 1000.0
PRIORITY_TYPES = frozenset(_W["priority_room_types"]["value"])
CORRIDOR_TYPES = frozenset(_W["corridor_room_types"]["value"])
EXTRA_REASON = "Bổ sung để phủ phòng {room} vì tường làm giảm tín hiệu."


def effective_radius_mm(ap, p, walls: list[dict], radius_mm: float = RADIUS_MM) -> float:
    """Bán kính phủ hiệu dụng theo hướng từ ap tới p, sau khi trừ suy hao của các tường đoạn đó cắt qua."""
    loss = sum(ATTEN_DB.get(w["material"], 0.0) for w in g.wall_crossings(ap, p, walls))
    return radius_mm * 10 ** (-loss / (10.0 * EXPONENT))


def _covered(ap, p, walls: list[dict]) -> bool:
    dist = math.hypot(p[0] - ap[0], p[1] - ap[1])
    if dist > RADIUS_MM:
        return False
    return dist <= effective_radius_mm(ap, p, walls)


def _covered_near(ap, p, near: list[dict]) -> bool:
    """Như _covered, nhưng chỉ xét các tường đã lọc bằng _walls_near (cho kết quả giống hệt)."""
    dist = math.hypot(p[0] - ap[0], p[1] - ap[1])
    if dist > RADIUS_MM:
        return False
    return dist <= effective_radius_mm(ap, p, near)


def _clear_points(poly: list, floor: Floor) -> list[tuple[float, float]]:
    """Điểm lưới trong đa giác, cách tường đủ xa (theo quy tắc chung)."""
    return [p for p in g.grid_points(poly, GRID_MM) if floor.wall_gap(p) >= WALL_CLEARANCE_MM]


def _open_rooms(floor: Floor) -> list[dict]:
    return [
        r for r in floor.rooms
        if r["type"] not in CLOSED and r["type"] not in EXCLUDED and r["type"] not in OUTDOOR_TYPES
    ]


def _closed_rooms(floor: Floor) -> list[dict]:
    return [
        r for r in floor.rooms
        if r["type"] in CLOSED and r["type"] not in EXCLUDED and r["type"] not in OUTDOOR_TYPES
    ]


def _usage_targets(floor: Floor) -> list[tuple[tuple[float, float], dict]]:
    """Điểm kiểm tra (điểm, phòng) trong mọi phòng cần sóng (trừ phòng loại trừ) trên tầng."""
    out: list[tuple[tuple[float, float], dict]] = []
    for room in floor.indoor_rooms():
        if room["type"] in EXCLUDED:
            continue
        out.extend((p, room) for p in _clear_points(room["polygon"], floor))
    return out


def indoor_coverage_percent(floor: Floor, aps: list[dict]) -> float:
    """Phần trăm điểm lưới trong các phòng cần sóng (trừ phòng loại trừ) được ít nhất một AP trên tầng phủ."""
    own = [(a["x"], a["y"]) for a in aps if a["floor_id"] == floor.id]
    targets = _usage_targets(floor)
    if not targets:
        return 100.0
    seen = sum(1 for p, _ in targets if any(_covered(ap, p, floor.walls) for ap in own))
    return round(100.0 * seen / len(targets), 1)


def _spread(points: list, count: int) -> list:
    """Chọn count điểm phân bố đều: điểm đầu gần tâm, mỗi điểm sau là điểm xa các điểm đã chọn nhất."""
    if not points or count <= 0:
        return []
    cx = sum(p[0] for p in points) / len(points)
    cy = sum(p[1] for p in points) / len(points)
    first = min(points, key=lambda p: (math.hypot(p[0] - cx, p[1] - cy), p))
    chosen = [first]
    while len(chosen) < min(count, len(points)):
        best, best_d = None, -1.0
        for p in points:
            if p in chosen:
                continue
            d = min(math.hypot(p[0] - c[0], p[1] - c[1]) for c in chosen)
            if d > best_d:
                best, best_d = p, d
        chosen.append(best)
    return chosen


def _ap(floor: Floor, p, reason: str) -> dict:
    room = floor.room_at(p)
    return {
        "type": "ap",
        "floor_id": floor.id,
        "room_id": room["id"] if room else None,
        "room_name": room["name"] if room else None,
        "x": float(p[0]),
        "y": float(p[1]),
        "direction_deg": 0.0,
        "reason": reason,
        "coverage": {"radius_mm": RADIUS_MM},
    }


def _candidates(floor: Floor) -> list[tuple[tuple[float, float], dict]]:
    """Vị trí trần ứng viên cho AP bổ sung: chỉ trong khu mở (không đặt AP thêm vào phòng kín)."""
    out: list[tuple[tuple[float, float], dict]] = []
    for room in _open_rooms(floor):
        for p in g.grid_points(room["polygon"], CANDIDATE_GRID_MM):
            if floor.wall_gap(p) >= WALL_CLEARANCE_MM:
                out.append((p, room))
    return out


def _best_candidate(cands, reach, covered, priority, placed, pool, need_priority: bool) -> int | None:
    """Chỉ số ứng viên trong pool phủ được nhiều điểm chưa phủ nhất. Hòa thì lấy ứng viên đứng trước (tất định)."""
    best, best_key = None, None
    for k in pool:
        p = cands[k][0]
        if any(math.hypot(p[0] - q[0], p[1] - q[1]) < MIN_GAP_MM for q in placed):
            continue
        new = [i for i in reach[k] if not covered[i]]
        if not new:
            continue
        prio_gain = sum(1 for i in new if i in priority)
        if need_priority and prio_gain == 0:
            continue
        key = (len(new), prio_gain)
        if best_key is None or key > best_key:
            best, best_key = k, key
    return best


def _walls_near(pos, walls: list[dict]) -> list[dict]:
    """Tường có thể cắt đoạn từ pos tới một điểm trong bán kính phủ. Lọc trước để không duyệt cả tầng cho mỗi cặp.

    Tường cắt đoạn (pos, p) với |p - pos| <= bán kính thì khoảng cách từ pos tới đường tâm tường cũng <= bán kính,
    nên lọc này không bỏ sót tường nào.
    """
    return [w for w in walls if g.dist_point_segment(pos, w["p1"], w["p2"]) <= RADIUS_MM + 1e-6]


def _fill_gaps(floor: Floor, aps: list[dict]) -> tuple[list[dict], float]:
    """Thêm AP bổ sung cho tầng cho tới khi đạt ngưỡng phủ, hết ứng viên, hoặc chạm trần AP.

    Trả về (danh sách AP bổ sung, tỉ lệ phủ đạt được tính theo phần trăm).
    """
    targets = _usage_targets(floor)
    if not targets:
        return [], 100.0
    walls = floor.walls
    placed = [(a["x"], a["y"]) for a in aps]
    placed_near = [_walls_near(pos, walls) for pos in placed]
    covered = [any(_covered_near(pos, p, near) for pos, near in zip(placed, placed_near)) for p, _ in targets]
    done = sum(covered)
    total = len(targets)
    priority = frozenset(i for i, (_, room) in enumerate(targets) if room["type"] in PRIORITY_TYPES)
    cands = _candidates(floor)
    # Chỉ cần khả năng phủ của điểm chưa phủ: điểm đã phủ không đem lại độ lợi cho ứng viên nào.
    uncovered0 = [i for i in range(total) if not covered[i]]
    reach = []
    for c, _ in cands:
        near = _walls_near(c, walls)
        reach.append(frozenset(i for i in uncovered0 if _covered_near(c, targets[i][0], near)))
    corridor = [k for k, (_, room) in enumerate(cands) if room["type"] in CORRIDOR_TYPES]
    extra: list[dict] = []

    while 100.0 * done / total < COVERAGE_TARGET_PCT and len(aps) + len(extra) < MAX_AP_PER_FLOOR:
        pick = None
        if any(i in priority and not covered[i] for i in range(total)):
            pick = _best_candidate(cands, reach, covered, priority, placed, corridor, need_priority=True)
        if pick is None:
            pick = _best_candidate(cands, reach, covered, priority, placed, range(len(cands)), need_priority=False)
        if pick is None:
            break

        pos, _ = cands[pick]
        new = [i for i in reach[pick] if not covered[i]]
        # Lý do nêu phòng nhận sóng (không phải phòng chứa AP). Nếu có phòng ưu tiên trong điểm mới phủ, nêu phòng đó.
        priority_new = [i for i in new if i in priority]
        gain_by_room = Counter(targets[i][1]["name"] for i in (priority_new or new))
        room_name = gain_by_room.most_common(1)[0][0]
        extra.append(_ap(floor, pos, EXTRA_REASON.format(room=room_name)))
        placed.append(pos)
        for i in new:
            covered[i] = True
        done += len(new)

    return extra, round(100.0 * done / total, 1)


def _plan_floor(floor: Floor, users: float) -> tuple[list[dict], list[dict]]:
    aps: list[dict] = []
    warnings: list[dict] = []
    for room in _closed_rooms(floor):
        p = g.interior_point(room["polygon"])
        aps.append(_ap(floor, p, f"Phòng kín {room['name']}: 1 AP cho mỗi phòng, gắn trần giữa phòng."))

    open_rooms = _open_rooms(floor)
    open_area = sum(r["area_m2"] for r in open_rooms)
    if open_area <= 0:
        return aps, warnings

    needed = math.ceil(open_area / SQM_MIN)
    if users > 0:
        needed = max(needed, math.ceil(users / USERS_MIN))
    count = max(1, needed)

    targets: list[tuple[float, float]] = []
    for room in open_rooms:
        targets.extend(_clear_points(room["polygon"], floor))
    if not targets:
        targets = [g.interior_point(r["polygon"]) for r in open_rooms]

    for p in _spread(targets, count):
        aps.append(_ap(floor, p, "Khu mở: AP gắn trần, phân bố đều theo diện tích và số người dùng."))

    extra, percent = _fill_gaps(floor, aps)
    aps.extend(extra)
    uncovered = 100.0 - percent
    if uncovered > UNCOVERED_WARN_PCT:
        warnings.append({
            "code": "wifi_chua_phu",
            "message": (f"{floor.name} còn khu cần sóng chưa được phủ ({uncovered:.1f}% điểm kiểm tra, "
                        f"đã dùng tối đa {MAX_AP_PER_FLOOR} AP trên tầng)."),
            "severity": "warning",
            "ref": floor.id,
        })
    return aps, warnings


def plan_wifi(floors: list[Floor], users_total: float) -> tuple[list[dict], list[dict]]:
    """AP cho cả công trình. users_total là tổng số người dùng wifi, chia theo diện tích khu mở từng tầng."""
    open_area = {f.id: sum(r["area_m2"] for r in _open_rooms(f)) for f in floors}
    total_open = sum(open_area.values())
    aps: list[dict] = []
    warnings: list[dict] = []
    for floor in floors:
        share = users_total * open_area[floor.id] / total_open if total_open > 0 else 0.0
        floor_aps, floor_warnings = _plan_floor(floor, share)
        aps.extend(floor_aps)
        warnings.extend(floor_warnings)
    return aps, warnings


def estimate_users(floors: list[Floor]) -> float:
    """Số người ước tính khi biểu mẫu không có: PEOPLE_PER_100M2 người cho mỗi 100 m² khu có sóng."""
    area = sum(r["area_m2"] for f in floors for r in f.indoor_rooms() if r["type"] not in EXCLUDED)
    return math.ceil(area * PEOPLE_PER_100M2 / 100.0)
