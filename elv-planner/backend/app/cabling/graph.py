"""Đồ thị đi cáp trên trần, theo lưới Hanan (mỗi tầng một đồ thị, nối bằng trục đứng và cầu thang).

Ý tưởng:
- Đường trục của mỗi tầng là các đường kẻ ngang và dọc đi qua: đỉnh phòng, tâm cửa, tâm hành lang, tâm phòng,
  tâm trục đứng/cầu thang, vị trí rack và thiết bị. Giao điểm các đường kẻ là nút (chỉ giữ nút nằm trong phòng).
- Cạnh nối hai nút liền kề trên cùng một đường kẻ, chỉ khi đoạn đó nằm trong mặt bằng.
- Cắt tường: không phải cửa đi thì bị phạt (khoan lỗ, nhưng vẫn cho phép). Đi qua nhãn tên phòng cũng bị phạt.
  Phạt chỉ dùng để chọn đường, không cộng vào chiều dài.
- Trục đứng và cầu thang: nối cùng tọa độ giữa các tầng, chi phí = chênh cao độ sàn.
- Dijkstra từ rack tới từng thiết bị. Hình sao: mỗi thiết bị một đường riêng về rack.

Chiều dài đo bằng mm. Nút là bộ ba (mã tầng, x, y) đã làm tròn 3 chữ số thập phân.
"""

from __future__ import annotations

import heapq
import math
from collections.abc import Iterable, Sequence

from app.design import geometry as g
from app.design.context import Floor, floors_of
from app.validation import RULES

NodeKey = tuple[str, float, float]
_ROUTE = RULES["cable"]["route_penalty_mm"]["value"]
WALL_PENALTY_MM = float(_ROUTE["wall"])
LABEL_PENALTY_MM = float(_ROUTE["label"])


def _key(floor_id: str, p) -> NodeKey:
    return (floor_id, round(float(p[0]), 3), round(float(p[1]), 3))


def segment_hits_rect(seg, rect) -> bool:
    """Đoạn (a, b) có chạm hoặc nằm trong hình chữ nhật (x0, y0, x1, y1) không."""
    a, b = seg
    x0, y0, x1, y1 = rect
    if max(a[0], b[0]) < x0 or min(a[0], b[0]) > x1 or max(a[1], b[1]) < y0 or min(a[1], b[1]) > y1:
        return False  # hộp bao của đoạn không chạm hình chữ nhật: loại ngay
    for p in (a, b):
        if x0 <= p[0] <= x1 and y0 <= p[1] <= y1:
            return True
    corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    return any(g.segments_intersect(a, b, corners[i], corners[(i + 1) % 4]) for i in range(4))


def _proper_cross_point(a, b, c, d):
    """Điểm cắt của hai đoạn không song song, hoặc None."""
    rx, ry = b[0] - a[0], b[1] - a[1]
    sx, sy = d[0] - c[0], d[1] - c[1]
    denom = rx * sy - ry * sx
    if abs(denom) < 1e-12:
        return None
    t = ((c[0] - a[0]) * sy - (c[1] - a[1]) * sx) / denom
    u = ((c[0] - a[0]) * ry - (c[1] - a[1]) * rx) / denom
    if not (-1e-9 <= t <= 1 + 1e-9 and -1e-9 <= u <= 1 + 1e-9):
        return None
    return (a[0] + t * rx, a[1] + t * ry)


class CableGraph:
    """Đồ thị đã dựng. route(nguồn, đích) trả về danh sách nút hoặc None nếu không đến được."""

    def __init__(self, elevation: dict[str, float]) -> None:
        self.elevation = elevation
        self.adj: dict[NodeKey, list[tuple[NodeKey, float]]] = {}
        self._cache: dict[NodeKey, tuple[dict, dict]] = {}

    def add_node(self, node: NodeKey) -> None:
        self.adj.setdefault(node, [])

    def add_edge(self, a: NodeKey, b: NodeKey, cost: float) -> None:
        self.add_node(a)
        self.add_node(b)
        self.adj[a].append((b, cost))
        self.adj[b].append((a, cost))

    def _dijkstra(self, src: NodeKey):
        if src in self._cache:
            return self._cache[src]
        dist = {src: 0.0}
        prev: dict[NodeKey, NodeKey] = {}
        heap = [(0.0, src)]
        while heap:
            d, u = heapq.heappop(heap)
            if d > dist.get(u, math.inf):
                continue
            for v, cost in self.adj.get(u, []):
                nd = d + cost
                if nd < dist.get(v, math.inf) - 1e-9:
                    dist[v] = nd
                    prev[v] = u
                    heapq.heappush(heap, (nd, v))
        self._cache[src] = (dist, prev)
        return dist, prev

    def route(self, src: NodeKey, dst: NodeKey) -> list[NodeKey] | None:
        if src not in self.adj or dst not in self.adj:
            return None
        dist, prev = self._dijkstra(src)
        if dst not in dist:
            return None
        path = [dst]
        while path[-1] != src:
            path.append(prev[path[-1]])
        path.reverse()
        return path

    def path_lengths(self, path: Sequence[NodeKey]) -> tuple[float, float]:
        """(ngang mm, đứng mm) của một đường đi. Đứng là chênh cao độ sàn khi đổi tầng."""
        horizontal = 0.0
        vertical = 0.0
        for (fa, xa, ya), (fb, xb, yb) in zip(path, path[1:]):
            if fa == fb:
                horizontal += math.hypot(xb - xa, yb - ya)
            else:
                vertical += abs(self.elevation[fb] - self.elevation[fa])
        return horizontal, vertical


DOOR_PROBE_REACH_MM = 1500.0  # từ tâm cửa tìm phòng gần nhất mỗi bên trong tầm này
DOOR_PROBE_STEP_MM = 25.0


def _room_at(floor: Floor, p) -> dict | None:
    """Phòng đầu tiên chứa điểm p (biên tính là trong), như Floor.room_at nhưng loại nhanh bằng hộp bao.
    Floor.room_at tính khoảng cách tới mọi cạnh của mọi phòng cho từng điểm; đồ thị gọi hàng triệu lần."""
    boxes = floor.__dict__.get("_room_boxes")
    if boxes is None:
        boxes = []
        for room in floor.rooms:
            xs = [v[0] for v in room["polygon"]]
            ys = [v[1] for v in room["polygon"]]
            boxes.append((min(xs) - 1e-6, min(ys) - 1e-6, max(xs) + 1e-6, max(ys) + 1e-6, room))
        floor.__dict__["_room_boxes"] = boxes
    x, y = p[0], p[1]
    for x0, y0, x1, y1, room in boxes:
        if x0 <= x <= x1 and y0 <= y <= y1 and _in_polygon_or_edge(x, y, room["polygon"]):
            return room
    return None


def _in_polygon_or_edge(x: float, y: float, poly) -> bool:
    """Điểm trong đa giác hoặc trên cạnh (biên tính là trong). Thử tia trước, chỉ khi tia báo ngoài mới xét biên
    (giống g.point_in_polygon(boundary=True) nhưng không tính khoảng cách tới mọi cạnh cho từng điểm)."""
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > y) != (yj > y) and x < xi + (y - yi) * (xj - xi) / (yj - yi):
            inside = not inside
        j = i
    if inside:
        return True
    j = n - 1
    for i in range(n):  # trên cạnh (sai số 1e-6 mm như g.point_in_polygon)
        xi, yi = poly[i]
        xj, yj = poly[j]
        j = i
        if x < min(xi, xj) - 1e-6 or x > max(xi, xj) + 1e-6 or y < min(yi, yj) - 1e-6 or y > max(yi, yj) + 1e-6:
            continue
        if g.dist_point_segment((x, y), (xi, yi), (xj, yj)) < 1e-6:
            return True
    return False


def _rooms_contain(floor: Floor, p) -> bool:
    return _room_at(floor, p) is not None


def _door_bridges(floor: Floor) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    """Cầu nối qua cửa đi. Phòng được dựng đến mép trong tường nên giữa hai phòng có khoảng hở bằng bề dày
    tường, và cửa nằm trong khoảng hở đó. Từ tâm cửa đi ra bốn hướng trục tới khi gặp phòng; mỗi hướng gặp
    phòng cho một cầu (tâm cửa -> điểm chạm phòng). Không dựa vào tường gắn với cửa (có thể gắn lệch)."""
    out = []
    steps = int(DOOR_PROBE_REACH_MM / DOOR_PROBE_STEP_MM)
    for o in floor.openings:
        if o.get("kind") != "cua_di":
            continue
        cx, cy = float(o["center_mm"][0]), float(o["center_mm"][1])
        if _rooms_contain(floor, (cx, cy)):
            continue  # phòng đã phủ tới cửa: không có khe cần nối
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            for i in range(1, steps + 1):
                p = (cx + dx * i * DOOR_PROBE_STEP_MM, cy + dy * i * DOOR_PROBE_STEP_MM)
                if _rooms_contain(floor, p):
                    out.append(((cx, cy), p))
                    break
    return out


def _wall_bridges(floor: Floor) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    """Cầu khoan xuyên tường giữa hai phòng kề nhau (bị phạt tường). Dùng khi bản vẽ thiếu cửa hoặc cửa gắn lệch:
    từ vài điểm trên mỗi cạnh phòng bắn tia vuông góc ra ngoài tối đa WALL_GAP_MAX_MM, gặp phòng khác thì nối."""
    out = []
    seen = set()
    steps = int(WALL_GAP_MAX_MM / DOOR_PROBE_STEP_MM)
    for room in floor.rooms:
        poly = room["polygon"]
        for i in range(len(poly)):
            (x1, y1), (x2, y2) = poly[i], poly[(i + 1) % len(poly)]
            length = math.hypot(x2 - x1, y2 - y1)
            if length < 400.0:
                continue
            nx, ny = (y2 - y1) / length, -(x2 - x1) / length
            for t in (0.2, 0.4, 0.6, 0.8):
                p = (x1 + (x2 - x1) * t, y1 + (y2 - y1) * t)
                for sign in (1, -1):
                    probe = (p[0] + sign * nx * 20.0, p[1] + sign * ny * 20.0)
                    if _room_at(floor, probe) is not None:
                        continue  # phía này là trong phòng (hoặc đã chạm phòng khác ngay), thử phía kia
                    for k in range(1, steps + 1):
                        q = (p[0] + sign * nx * k * DOOR_PROBE_STEP_MM, p[1] + sign * ny * k * DOOR_PROBE_STEP_MM)
                        other = _room_at(floor, q)
                        if other is not None:
                            if other is not room:
                                key = (round(p[0]), round(p[1]), round(q[0]), round(q[1]))
                                if key not in seen:
                                    seen.add(key)
                                    out.append((p, q))
                            break
    return out


WALL_GAP_MAX_MM = 600.0  # khe hở tối đa giữa hai phòng mà dây được khoan xuyên (bề dày tường), có phạt
GAP_STEP_MM = 50.0


def _segment_gaps(floor: Floor, a, b) -> int | None:
    """Số khe ngoài phòng mà đoạn (a, b) phải xuyên qua. 0 = nằm hẳn trong phòng. None = đi qua vùng ngoài phòng
    quá rộng (ngoài nhà, giữa hai phòng xa nhau), không cho đi. Phòng chỉ dựng đến mép trong tường nên hai phòng
    kề nhau cách nhau đúng bề dày tường; khoan xuyên khe đó là được phép nhưng bị phạt (xem _connect)."""
    length = math.hypot(b[0] - a[0], b[1] - a[1])
    steps = max(1, int(length / GAP_STEP_MM))
    gaps = 0
    run = 0.0
    memo = floor.__dict__.setdefault("_inside_memo", {})
    for i in range(1, steps):
        t = i / steps
        p = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
        key = (round(p[0] / 10.0), round(p[1] / 10.0))
        inside = memo.get(key)
        if inside is None:
            inside = memo[key] = _rooms_contain(floor, p)
        if inside:
            if run > 0:
                gaps += 1
            run = 0.0
        else:
            run += length / steps
            if run > WALL_GAP_MAX_MM:
                return None
    if run > 0:
        return None  # đoạn kết thúc ngoài phòng, không phải khe giữa hai phòng
    return gaps


def _wall_penalty(floor: Floor, a, b) -> float:
    """Phạt cho mọi tường mà đoạn (a, b) cắt ngang, trừ khi cắt đúng vị trí cửa đi."""
    penalty = 0.0
    openings = [o for o in floor.openings if o.get("kind") == "cua_di"]
    for wall in floor.walls:
        cross = _proper_cross_point(a, b, wall["p1"], wall["p2"])
        if cross is None:
            continue
        if _through_door(cross, wall, openings):
            continue
        penalty += WALL_PENALTY_MM
    return penalty


def _through_door(cross, wall, openings) -> bool:
    p1 = wall["p1"]
    dist_cross = math.hypot(cross[0] - p1[0], cross[1] - p1[1])
    for o in openings:
        if o["wall_id"] != wall["id"]:
            continue
        c = o["center_mm"]
        dist_center = math.hypot(c[0] - p1[0], c[1] - p1[1])
        if abs(dist_cross - dist_center) <= float(o["width_mm"]) / 2.0 + 1e-6:
            return True
    return False


def _label_penalty(label_boxes: Iterable, a, b) -> float:
    return sum(LABEL_PENALTY_MM for _, rect in label_boxes if segment_hits_rect((a, b), rect))


TRAY_COST_FACTOR = 0.4  # đi dọc máng được tính rẻ hơn 0.4 lần chiều dài để dây ưu tiên máng đã vẽ (giả định)
TRAY_STUB_MAX_MM = 15000.0  # thiết bị cách máng xa hơn mức này không nối vào máng
TRAY_STUB_CANDIDATES = 3  # mỗi điểm cần nối thử tối đa bấy nhiêu đoạn máng gần nhất
TRAY_JOIN_TOL_MM = 100.0  # đầu máng cách một máng khác trong mức này thì coi là nối vào máng đó


def _r(p) -> tuple[float, float]:
    return (round(float(p[0]), 3), round(float(p[1]), 3))


def _tray_segments(trays, by_id) -> dict[str, list]:
    """Máng theo tầng thành các đoạn thẳng (bỏ tầng không có, điểm trùng và đoạn dưới 1 mm)."""
    out: dict[str, list] = {}
    for tray in trays or []:
        fid = tray.get("floor_id")
        if fid not in by_id:
            continue
        pts = [_r(p) for p in tray.get("points", [])]
        for a, b in zip(pts, pts[1:]):
            if math.hypot(b[0] - a[0], b[1] - a[1]) >= 1.0:
                out.setdefault(fid, []).append((a, b))
    return out


def _closest_on_segment(p, seg) -> tuple[float, tuple[float, float], float]:
    """(khoảng cách, điểm gần nhất, tham số t trước khi cắt về [0, 1]) từ p tới đoạn seg."""
    (ax, ay), (bx, by) = seg
    dx, dy = bx - ax, by - ay
    t_raw = ((p[0] - ax) * dx + (p[1] - ay) * dy) / (dx * dx + dy * dy)
    t = max(0.0, min(1.0, t_raw))
    q = (ax + t * dx, ay + t * dy)
    return math.hypot(p[0] - q[0], p[1] - q[1]), q, t_raw


def _tray_network(segs, attach) -> tuple[list, list]:
    """Mạng máng của một tầng. Trả (cạnh máng, đoạn nối).

    Cạnh máng: các đoạn máng đã tách tại điểm giao, chỗ đầu máng chạm máng khác và chân vuông góc của điểm cần nối.
    Đoạn nối: từ mỗi điểm cần nối (thiết bị, rack, trục đứng) vuông góc tới TRAY_STUB_CANDIDATES đoạn máng gần nhất.
    Chỉ nối vuông góc trong phạm vi đoạn máng (đường dây Manhattan), điểm nằm ngoài phạm vi thì dùng đường thường."""
    pts_on = [{s[0], s[1]} for s in segs]
    extra: list = []
    for i, s in enumerate(segs):
        for j in range(i + 1, len(segs)):
            p = _proper_cross_point(s[0], s[1], segs[j][0], segs[j][1])
            if p is not None:
                pts_on[i].add(_r(p))
                pts_on[j].add(_r(p))
    for j, t in enumerate(segs):
        for end in t:
            for i, s in enumerate(segs):
                if i == j:
                    continue
                d, q, _ = _closest_on_segment(end, s)
                if d <= TRAY_JOIN_TOL_MM:
                    pts_on[i].add(_r(q))
                    if d > 1e-3:
                        extra.append((end, _r(q)))
    stubs: list = []
    for a in attach:
        cands = []
        for i, s in enumerate(segs):
            d, q, t_raw = _closest_on_segment(a, s)
            if -1e-9 <= t_raw <= 1 + 1e-9 and d <= TRAY_STUB_MAX_MM:
                cands.append((d, i, q))
        cands.sort(key=lambda c: c[0])
        for d, i, q in cands[:TRAY_STUB_CANDIDATES]:
            if d < 1e-3:
                pts_on[i].add(_r(a))
            else:
                pts_on[i].add(_r(q))
                stubs.append((_r(a), _r(q)))
    edges: list = []
    for i, s in enumerate(segs):
        start = s[0]
        ordered = sorted(pts_on[i], key=lambda p: (p[0] - start[0]) ** 2 + (p[1] - start[1]) ** 2)
        edges.extend((p, q) for p, q in zip(ordered, ordered[1:]) if p != q)
    return edges + extra, stubs


def build_graph(plan: dict, anchors: Iterable[tuple[str, tuple[float, float]]],
                label_boxes: dict[str, list] | None = None, trays: list[dict] | None = None) -> CableGraph:
    """Dựng đồ thị cho mặt bằng. anchors: danh sách (mã tầng, (x, y)) phải có trong đồ thị (rack, thiết bị).

    trays: máng cáp đã vẽ, [{floor_id, points: [[x, y], ...]}]. Có máng thì thiết bị, rack và trục đứng nối vuông góc
    vào máng gần nhất, và đi dọc máng được ưu tiên (TRAY_COST_FACTOR). Máng xuyên tường không bị phạt tường."""
    anchors = list(anchors)
    floors = floors_of(plan)
    by_id = {f.id: f for f in floors}
    raw_floors = {fl["id"]: fl for fl in plan["floors"]}
    elevation = {f.id: f.elevation_mm for f in floors}
    label_boxes = label_boxes or {}

    xs: dict[str, set[float]] = {f.id: set() for f in floors}
    ys: dict[str, set[float]] = {f.id: set() for f in floors}
    forced: set[NodeKey] = set()
    verticals: list[tuple[NodeKey, NodeKey]] = []
    bridges: dict[str, list] = {}
    wall_bridges: dict[str, list] = {}
    riser_centres: dict[str, dict[str, tuple[float, float]]] = {}
    riser_through: dict[str, list[str]] = {}
    riser_spots: dict[str, list[tuple[float, float]]] = {}

    def track(fid: str, p, force: bool = False):
        if fid not in by_id:
            return
        xs[fid].add(round(float(p[0]), 3))
        ys[fid].add(round(float(p[1]), 3))
        if force:
            forced.add(_key(fid, p))

    for f in floors:
        for room in f.rooms:
            for vx, vy in room["polygon"]:
                track(f.id, (vx, vy))
            track(f.id, g.centroid(room["polygon"]))
        for w in f.walls:
            track(f.id, w["p1"])
            track(f.id, w["p2"])
        for o in f.openings:
            track(f.id, o["center_mm"])
        bridges[f.id] = _door_bridges(f)
        wall_bridges[f.id] = _wall_bridges(f)
        for a, b in bridges[f.id] + wall_bridges[f.id]:
            track(f.id, a, force=True)
            track(f.id, b, force=True)
        for riser in f.risers:
            x, y = riser["position_mm"]
            w, d = riser["size_mm"]
            riser_centres.setdefault(riser["id"], {})[f.id] = (x + w / 2.0, y + d / 2.0)
            riser_through[riser["id"]] = [t for t in riser["through_floor_ids"] if t in by_id]
        for stair in raw_floors[f.id].get("stairs", []):
            centre = g.centroid(stair["polygon"])
            track(f.id, centre, force=True)
            target = stair["to_floor_id"]
            if target in by_id:
                track(target, centre, force=True)
                verticals.append((_key(f.id, centre), _key(target, centre)))

    # Trục đứng: cùng mã có thể khai báo ở nhiều tầng với vị trí riêng (các mặt bằng vẽ cạnh nhau trên một
    # bản vẽ nên tọa độ mỗi tầng lệch nhau). Tầng không khai báo riêng dùng cùng tọa độ với tầng khai báo đầu tiên.
    for riser_id, through in riser_through.items():
        own = riser_centres[riser_id]
        fallback = next(iter(own.values()))
        spots = {t: own.get(t, fallback) for t in through}
        for t, centre in spots.items():
            track(t, centre, force=True)
            riser_spots.setdefault(t, []).append(centre)
        for a_floor, b_floor in _pairs(through):
            verticals.append((_key(a_floor, spots[a_floor]), _key(b_floor, spots[b_floor])))

    for fid, p in anchors:
        track(fid, p, force=True)

    graph = CableGraph(elevation)
    for f in floors:
        sx = sorted(xs[f.id])
        sy = sorted(ys[f.id])
        valid = set()
        for x in sx:
            for y in sy:
                k = _key(f.id, (x, y))
                if k in forced or _rooms_contain(f, (x, y)):
                    valid.add((x, y))
                    graph.add_node(k)

        # Cạnh ngang: nối các nút liền kề trên cùng một hàng y.
        for y in sy:
            prev = None
            for x in sx:
                if (x, y) not in valid:
                    continue  # nút ngoài phòng (khe tường): giữ nút trước để nối xuyên khe
                gaps = _segment_gaps(f, prev, (x, y)) if prev is not None else None
                if gaps is not None:
                    _connect(graph, f, prev, (x, y), label_boxes, gaps)
                prev = (x, y)
        # Cạnh dọc: nối các nút liền kề trên cùng một cột x.
        for x in sx:
            prev = None
            for y in sy:
                if (x, y) not in valid:
                    continue  # nút ngoài phòng (khe tường): giữ nút trước để nối xuyên khe
                gaps = _segment_gaps(f, prev, (x, y)) if prev is not None else None
                if gaps is not None:
                    _connect(graph, f, prev, (x, y), label_boxes, gaps)
                prev = (x, y)

    for f in floors:  # cầu qua cửa: tâm cửa -> phòng hai bên, không phạt tường (đi đúng lối cửa)
        for a, b in bridges.get(f.id, []):
            cost = math.hypot(b[0] - a[0], b[1] - a[1]) + _label_penalty(label_boxes.get(f.id, []), a, b)
            graph.add_edge(_key(f.id, a), _key(f.id, b), cost)
        for a, b in wall_bridges.get(f.id, []):  # khoan xuyên tường: bị phạt như cắt tường không có cửa
            cost = (math.hypot(b[0] - a[0], b[1] - a[1]) + WALL_PENALTY_MM
                    + _label_penalty(label_boxes.get(f.id, []), a, b))
            graph.add_edge(_key(f.id, a), _key(f.id, b), cost)
    for a, b in verticals:
        graph.add_edge(a, b, abs(elevation[b[0]] - elevation[a[0]]))
    for fid, segs in _tray_segments(trays, by_id).items():
        floor = by_id[fid]
        attach = [p for a_fid, p in anchors if a_fid == fid] + riser_spots.get(fid, [])
        tray_edges, stubs = _tray_network(segs, attach)
        for a, b in tray_edges:  # dọc máng: rẻ hơn, và xuyên tường theo ý người vẽ máng nên không phạt tường
            graph.add_edge(_key(fid, a), _key(fid, b), TRAY_COST_FACTOR * math.hypot(b[0] - a[0], b[1] - a[1]))
        for a, b in stubs:  # từ thiết bị vuông góc vào máng: tính đủ chiều dài, có phạt tường và nhãn
            cost = (math.hypot(b[0] - a[0], b[1] - a[1]) + _wall_penalty(floor, a, b)
                    + _label_penalty(label_boxes.get(fid, []), a, b))
            graph.add_edge(_key(fid, a), _key(fid, b), cost)
    for fid, p in anchors:
        graph.add_node(_key(fid, p))
    return graph


def _connect(graph: CableGraph, floor: Floor, a, b, label_boxes, gaps: int = 0) -> None:
    length = math.hypot(b[0] - a[0], b[1] - a[1])
    wall = _wall_penalty(floor, a, b)
    if gaps and wall == 0.0:
        wall = WALL_PENALTY_MM * gaps  # khe giữa hai phòng không có tường trong dữ liệu: vẫn tính là khoan tường
    cost = length + wall + _label_penalty(label_boxes.get(floor.id, []), a, b)
    graph.add_edge(_key(floor.id, a), _key(floor.id, b), cost)


def _pairs(items: list[str]):
    for i, a in enumerate(items):
        for b in items[i + 1:]:
            yield a, b
