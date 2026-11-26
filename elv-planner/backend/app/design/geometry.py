"""Hình học phẳng cho bố trí thiết bị. Đơn vị mm, góc tính bằng độ.

Quy ước hướng: 0 = trục +y (Bắc), tăng theo chiều kim đồng hồ (cùng quy ước north_deg của plan).
Hàm thuần, không phụ thuộc cơ sở dữ liệu, không ngẫu nhiên: cùng đầu vào cho cùng kết quả.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence

Point = tuple[float, float]
EPS = 1e-9


def _pt(p) -> Point:
    return (float(p[0]), float(p[1]))


def area_m2(poly: Sequence) -> float:
    """Diện tích đa giác (shoelace), đổi từ mm² sang m²."""
    total = 0.0
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        total += x1 * y2 - x2 * y1
    return abs(total) / 2.0 / 1e6


def centroid(poly: Sequence) -> Point:
    """Tâm diện tích của đa giác. Với đa giác suy biến (diện tích 0) trả trung bình các đỉnh."""
    n = len(poly)
    a = 0.0
    cx = 0.0
    cy = 0.0
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        cross = x1 * y2 - x2 * y1
        a += cross
        cx += (x1 + x2) * cross
        cy += (y1 + y2) * cross
    if abs(a) < EPS:
        return (sum(p[0] for p in poly) / n, sum(p[1] for p in poly) / n)
    return (cx / (3 * a), cy / (3 * a))


def dist_point_segment(p, a, b) -> float:
    ax, ay = _pt(a)
    bx, by = _pt(b)
    px, py = _pt(p)
    dx, dy = bx - ax, by - ay
    length2 = dx * dx + dy * dy
    if length2 < EPS:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / length2))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _edges(poly: Sequence):
    n = len(poly)
    return [(poly[i], poly[(i + 1) % n]) for i in range(n)]


def dist_to_boundary(p, poly: Sequence) -> float:
    """Khoảng cách từ điểm đến cạnh gần nhất của đa giác."""
    return min(dist_point_segment(p, a, b) for a, b in _edges(poly))


def point_in_polygon(p, poly: Sequence, boundary: bool = True) -> bool:
    """Điểm có nằm trong đa giác không (thuật toán tia). Điểm trên cạnh tính theo tham số boundary."""
    px, py = _pt(p)
    if dist_to_boundary((px, py), poly) < 1e-6:
        return boundary
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > py) != (yj > py):
            x_cross = xi + (py - yi) * (xj - xi) / (yj - yi)
            if px < x_cross:
                inside = not inside
        j = i
    return inside


def _orient(a, b, c) -> float:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _on_segment(a, b, c) -> bool:
    return (min(a[0], b[0]) - EPS <= c[0] <= max(a[0], b[0]) + EPS
            and min(a[1], b[1]) - EPS <= c[1] <= max(a[1], b[1]) + EPS)


def segments_intersect(a, b, c, d) -> bool:
    """Hai đoạn thẳng có cắt nhau hoặc chạm nhau không (kể cả đầu mút)."""
    a, b, c, d = _pt(a), _pt(b), _pt(c), _pt(d)
    o1 = _orient(a, b, c)
    o2 = _orient(a, b, d)
    o3 = _orient(c, d, a)
    o4 = _orient(c, d, b)
    if ((o1 > EPS and o2 < -EPS) or (o1 < -EPS and o2 > EPS)) and \
       ((o3 > EPS and o4 < -EPS) or (o3 < -EPS and o4 > EPS)):
        return True
    if abs(o1) <= EPS and _on_segment(a, b, c):
        return True
    if abs(o2) <= EPS and _on_segment(a, b, d):
        return True
    if abs(o3) <= EPS and _on_segment(c, d, a):
        return True
    if abs(o4) <= EPS and _on_segment(c, d, b):
        return True
    return False


def heading(origin, target) -> float:
    """Hướng từ origin đến target, độ, 0 = +y, theo chiều kim đồng hồ, trong [0, 360)."""
    dx = target[0] - origin[0]
    dy = target[1] - origin[1]
    return math.degrees(math.atan2(dx, dy)) % 360.0


def angle_diff(a: float, b: float) -> float:
    """Chênh lệch góc nhỏ nhất giữa hai hướng, trong [0, 180]."""
    d = abs(a - b) % 360.0
    return min(d, 360.0 - d)


def wall_crossings(p, q, walls: Iterable[dict]) -> list[dict]:
    """Các tường mà đoạn p-q cắt qua (tính theo đường tâm tường)."""
    return [w for w in walls if segments_intersect(p, q, w["p1"], w["p2"])]


def wall_clearance(p, walls: Iterable[dict]) -> float:
    """Khoảng trống từ điểm đến mép tường gần nhất: khoảng cách đến đường tâm trừ nửa bề dày.

    Âm hoặc 0 nghĩa là điểm nằm trên hoặc trong tường. Không có tường thì trả vô cực.
    """
    best = math.inf
    for w in walls:
        gap = dist_point_segment(p, w["p1"], w["p2"]) - w["thickness_mm"] / 2.0
        best = min(best, gap)
    return best


def in_sector(apex, dir_deg: float, fov_deg: float, range_mm: float, p) -> bool:
    """Điểm có nằm trong quạt nhìn (không xét tường) không."""
    distance = math.hypot(p[0] - apex[0], p[1] - apex[1])
    if distance > range_mm + 1e-6:
        return False
    if distance < 1e-6:
        return True
    return angle_diff(heading(apex, p), dir_deg) <= fov_deg / 2.0 + 1e-9


def camera_sees(apex, dir_deg: float, fov_deg: float, range_mm: float, p, walls: Sequence[dict]) -> bool:
    """Camera có nhìn thấy điểm p không: nằm trong quạt và không bị tường chắn."""
    if not in_sector(apex, dir_deg, fov_deg, range_mm, p):
        return False
    return not wall_crossings(apex, p, walls)


def coverage_percent(targets: Sequence, cameras: Sequence[dict], walls: Sequence[dict]) -> float:
    """Phần trăm điểm mục tiêu được ít nhất một camera nhìn thấy. Không có mục tiêu thì 100.

    cameras: danh sách {apex, dir_deg, fov_deg, range_mm}.
    """
    if not targets:
        return 100.0
    seen = 0
    for p in targets:
        if any(camera_sees(c["apex"], c["dir_deg"], c["fov_deg"], c["range_mm"], p, walls)
               for c in cameras):
            seen += 1
    return round(100.0 * seen / len(targets), 1)


def view_polygon(apex, dir_deg: float, fov_deg: float, range_mm: float, walls: Sequence[dict],
                 steps: int = 48) -> list[Point]:
    """Đa giác quạt nhìn, cắt bởi tường: mỗi tia dừng ở tường đầu tiên gặp phải.

    Trả về danh sách điểm bắt đầu từ apex, theo thứ tự góc tăng dần. Có steps+1 tia.
    """
    apex_pt = _pt(apex)
    points: list[Point] = [apex_pt]
    start = dir_deg - fov_deg / 2.0
    for k in range(steps + 1):
        angle = math.radians(start + fov_deg * k / steps)
        # Hướng 0 = +y, theo chiều kim đồng hồ: vector (sin, cos).
        dx, dy = math.sin(angle), math.cos(angle)
        reach = range_mm
        for w in walls:
            hit = _ray_segment_distance(apex_pt, dx, dy, w["p1"], w["p2"])
            if hit is not None and hit < reach:
                reach = hit
        points.append((apex_pt[0] + dx * reach, apex_pt[1] + dy * reach))
    return points


def _ray_segment_distance(origin: Point, dx: float, dy: float, a, b) -> float | None:
    """Khoảng cách dọc tia (origin, hướng d) đến đoạn a-b, hoặc None nếu không cắt."""
    sx, sy = b[0] - a[0], b[1] - a[1]
    denom = dx * sy - dy * sx
    if abs(denom) < EPS:
        return None
    qx, qy = a[0] - origin[0], a[1] - origin[1]
    t = (qx * sy - qy * sx) / denom
    u = (qx * dy - qy * dx) / denom
    if t >= 0 and -EPS <= u <= 1 + EPS:
        return t
    return None


def grid_points(poly: Sequence, step_mm: float) -> list[Point]:
    """Điểm lưới nằm trong đa giác (không tính biên). Thứ tự cố định: theo x rồi theo y."""
    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    points: list[Point] = []
    x = math.floor(min(xs) / step_mm) * step_mm + step_mm
    while x < max(xs):
        y = math.floor(min(ys) / step_mm) * step_mm + step_mm
        while y < max(ys):
            if point_in_polygon((x, y), poly, boundary=False):
                points.append((x, y))
            y += step_mm
        x += step_mm
    return points


def interior_point(poly: Sequence, step_mm: float = 100.0) -> Point:
    """Điểm nằm trong đa giác, xa biên nhất (tìm trên lưới). Dùng để đặt thiết bị trần ở giữa phòng."""
    best = None
    best_d = -1.0
    for p in grid_points(poly, step_mm):
        d = dist_to_boundary(p, poly)
        if d > best_d + EPS:
            best, best_d = p, d
    if best is None:
        return centroid(poly)
    return best
