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


def _rooms_contain(floor: Floor, p) -> bool:
    return floor.room_at(p) is not None


def _segment_inside(floor: Floor, a, b) -> bool:
    for t in (0.25, 0.5, 0.75):
        p = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
        if not _rooms_contain(floor, p):
            return False
    return True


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


def build_graph(plan: dict, anchors: Iterable[tuple[str, tuple[float, float]]],
                label_boxes: dict[str, list] | None = None) -> CableGraph:
    """Dựng đồ thị cho mặt bằng. anchors: danh sách (mã tầng, (x, y)) phải có trong đồ thị (rack, thiết bị)."""
    floors = floors_of(plan)
    by_id = {f.id: f for f in floors}
    raw_floors = {fl["id"]: fl for fl in plan["floors"]}
    elevation = {f.id: f.elevation_mm for f in floors}
    label_boxes = label_boxes or {}

    xs: dict[str, set[float]] = {f.id: set() for f in floors}
    ys: dict[str, set[float]] = {f.id: set() for f in floors}
    forced: set[NodeKey] = set()
    verticals: list[tuple[NodeKey, NodeKey]] = []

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
        for riser in f.risers:
            x, y = riser["position_mm"]
            w, d = riser["size_mm"]
            centre = (x + w / 2.0, y + d / 2.0)
            through = [t for t in riser["through_floor_ids"] if t in by_id]
            for t in through:
                track(t, centre, force=True)
            for a_floor, b_floor in _pairs(through):
                verticals.append((_key(a_floor, centre), _key(b_floor, centre)))
        for stair in raw_floors[f.id].get("stairs", []):
            centre = g.centroid(stair["polygon"])
            track(f.id, centre, force=True)
            target = stair["to_floor_id"]
            if target in by_id:
                track(target, centre, force=True)
                verticals.append((_key(f.id, centre), _key(target, centre)))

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
                    prev = None
                    continue
                if prev is not None and _segment_inside(f, prev, (x, y)):
                    _connect(graph, f, prev, (x, y), label_boxes)
                prev = (x, y)
        # Cạnh dọc: nối các nút liền kề trên cùng một cột x.
        for x in sx:
            prev = None
            for y in sy:
                if (x, y) not in valid:
                    prev = None
                    continue
                if prev is not None and _segment_inside(f, prev, (x, y)):
                    _connect(graph, f, prev, (x, y), label_boxes)
                prev = (x, y)

    for a, b in verticals:
        graph.add_edge(a, b, abs(elevation[b[0]] - elevation[a[0]]))
    for fid, p in anchors:
        graph.add_node(_key(fid, p))
    return graph


def _connect(graph: CableGraph, floor: Floor, a, b, label_boxes) -> None:
    length = math.hypot(b[0] - a[0], b[1] - a[1])
    cost = length + _wall_penalty(floor, a, b) + _label_penalty(label_boxes.get(floor.id, []), a, b)
    graph.add_edge(_key(floor.id, a), _key(floor.id, b), cost)


def _pairs(items: list[str]):
    for i, a in enumerate(items):
        for b in items[i + 1:]:
            yield a, b
