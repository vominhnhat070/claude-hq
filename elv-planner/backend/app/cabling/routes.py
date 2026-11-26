"""Polyline vuông góc cho từng tuyến, tách làn song song trên đoạn dùng chung, đếm giao cắt, đếm đè nhãn.

Quy ước: polyline là danh sách (mã tầng, (x, y)) theo thứ tự đi từ thiết bị về rack (hoặc ngược lại, không quan trọng).

Làn: mỗi cạnh của đồ thị được nhiều tuyến dùng chung thì các tuyến xếp thành làn cách nhau spacing_mm.
Thứ tự làn theo hướng rẽ ở cuối đoạn: tuyến rẽ trái nằm bên trái, rẽ phải nằm bên phải, đi thẳng ở giữa.
Cách này giảm giao cắt ở các điểm rẽ, nhưng không loại bỏ hết. Số giao cắt được đếm và báo cáo.

Một tuyến đi qua nhiều cạnh có làn khác nhau thì tại điểm nối thêm một đoạn nhảy vuông góc (vẫn là Manhattan).
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence

from app.cabling.graph import segment_hits_rect

NodeKey = tuple[str, float, float]
PolyPoint = tuple[str, tuple[float, float]]

_CAMERA = {"camera_dome", "camera_body"}


def run_color(device_type: str) -> str:
    """Camera đỏ, wifi xanh. Loại khác không phải tuyến cáp."""
    if device_type in _CAMERA:
        return "camera"
    if device_type == "ap":
        return "wifi"
    raise ValueError(f"Loại thiết bị '{device_type}' không có tuyến cáp.")


def _unit(dx: float, dy: float) -> tuple[float, float]:
    length = math.hypot(dx, dy)
    return dx / length, dy / length


def _cross(d1, d2) -> float:
    return d1[0] * d2[1] - d1[1] * d2[0]


def _steps(path: Sequence[NodeKey]) -> list[dict]:
    steps = []
    for i in range(len(path) - 1):
        fa, xa, ya = path[i]
        fb, xb, yb = path[i + 1]
        if fa == fb:
            d = _unit(xb - xa, yb - ya)
            steps.append({"kind": "plan", "floor": fa, "u": (xa, ya), "v": (xb, yb), "d": d,
                          "n": (-d[1], d[0]), "a": 0.0, "index": i})
        else:
            steps.append({"kind": "riser", "floor_from": fa, "floor_to": fb, "at": (xa, ya), "index": i})
    return steps


def _canon(u: NodeKey, v: NodeKey) -> tuple[NodeKey, NodeKey]:
    return (u, v) if u <= v else (v, u)


def _step_codes(steps: list[dict]) -> list[tuple]:
    """Mã rẽ của từng bước theo hướng đi từ rack ra. Mã nhỏ hơn đứng trước trong thứ tự làn (bên trái trước).

    So với bước trước: rẽ trái (0), đi thẳng (1), rẽ phải (2). Đổi tầng (đứng) cũng là đi thẳng về mặt làn, nên
    mã (1, tầng đích): đoạn đứng không chiếm làn, nó nằm giữa nhánh thẳng và nhánh rẽ phải, không cắt chúng.
    Bước đầu, hoặc bước ngay sau một bước đứng: mã tuyệt đối (10 + chỉ số hướng).
    Hai tuyến chung một bước thì mã các bước trước đó giống nhau, nên khóa so sánh là thứ tự DFS của cây.
    """
    codes: list[tuple] = []
    prev = None
    for st in steps:
        if st["kind"] != "plan":
            codes.append((1, str(st["floor_to"])))
            prev = None
            continue
        d = st["d"]
        if prev is None:
            idx = 0 if d[0] > 0.5 else (1 if d[1] > 0.5 else (2 if d[0] < -0.5 else 3))
            codes.append((10 + idx, ""))
        else:
            cross = _cross(prev, d)
            if cross > 1e-9:
                codes.append((0, ""))
            elif cross < -1e-9:
                codes.append((2, ""))
            else:
                codes.append((1, ""))
        prev = d
    return codes


def _assign_lanes(paths: Mapping[str, Sequence[NodeKey]], spacing_mm: float) -> dict[tuple[str, int], float]:
    """Độ lệch làn (dương = bên trái theo hướng đi từ rack) cho từng bước đi trên mặt bằng.

    Các tuyến xuất phát từ cùng một rack nên hợp thành một cây. Thứ tự làn trên mỗi đoạn có hướng là thứ tự
    DFS của cây: so sánh chuỗi mã rẽ từ rack tới đích (xem _step_codes). Tất định, không phụ thuộc thứ tự dict.

    Ràng buộc hình học: tại góc rẽ, điểm góc là giao của hai đường lệch làn. Nếu đoạn kề quá ngắn so với làn,
    điểm góc bị đẩy lùi qua điểm đầu đoạn và polyline quay ngược. Vì vậy khoảng cách làn của một bó bị co lại
    theo đoạn ngắn nhất nằm kề nó (nút đầu hoặc cuối), và không vượt spacing_mm. Co lại không đổi thứ tự làn.
    """
    keys: dict[str, tuple] = {}
    bundles: dict[tuple[NodeKey, NodeKey], list[tuple[tuple, str, int]]] = {}
    edge_len: dict[frozenset, float] = {}
    incident: dict[NodeKey, set[frozenset]] = {}
    for run_id in sorted(paths):
        steps = _steps(paths[run_id])
        keys[run_id] = tuple(_step_codes(steps))
        for k, st in enumerate(steps):
            if st["kind"] != "plan":
                continue
            u = (st["floor"], st["u"][0], st["u"][1])
            v = (st["floor"], st["v"][0], st["v"][1])
            bundles.setdefault((u, v), []).append((keys[run_id], run_id, k))
            edge = frozenset((u, v))
            edge_len[edge] = math.hypot(st["v"][0] - st["u"][0], st["v"][1] - st["u"][1])
            incident.setdefault(u, set()).add(edge)
            incident.setdefault(v, set()).add(edge)

    # Bó có nhiều tuyến: làn xếp đều quanh tâm. Bó một tuyến: giữ làn của đoạn trước (không đổi làn khi đi thẳng).
    centred: dict[tuple[str, int], float] = {}
    for (u, v), members in bundles.items():
        members.sort(key=lambda it: (it[0], it[1], it[2]))
        n = len(members)
        if n == 1:
            continue
        near = incident[u] | incident[v]
        cap = min(edge_len[e] for e in near) / 2.0
        spacing = min(spacing_mm, 2.0 * cap / (n - 1))
        for rank, (_, run_id, k) in enumerate(members):
            centred[(run_id, k)] = ((n - 1) / 2.0 - rank) * spacing

    bundle_size = {key: len(members) for key, members in bundles.items()}
    offsets: dict[tuple[str, int], float] = {}
    for run_id in sorted(paths):
        steps = _steps(paths[run_id])
        plane = [st for st in steps if st["kind"] == "plan"]
        last = 0.0
        for j, st in enumerate(plane):
            k = st["index"]
            u = (st["floor"], st["u"][0], st["u"][1])
            v = (st["floor"], st["v"][0], st["v"][1])
            if bundle_size[(u, v)] > 1:
                last = centred[(run_id, k)]
            # Đoạn cuối của tuyến chạm thiết bị đúng tâm, không giữ làn.
            offsets[(run_id, k)] = 0.0 if j == len(plane) - 1 else last
    return offsets


def _points(run_id: str, steps: list[dict], path: Sequence[NodeKey], offsets) -> list[PolyPoint]:
    for st in steps:
        if st["kind"] == "plan":
            st["a"] = offsets.get((run_id, st["index"]), 0.0)
    if not steps:
        return [(path[0][0], (path[0][1], path[0][2]))] if path else []

    def at(st: dict, base, use_offset_normal: bool):
        return (base[0] + st["a"] * st["n"][0], base[1] + st["a"] * st["n"][1]) if use_offset_normal else base

    pts: list[PolyPoint] = []
    first = steps[0]
    if first["kind"] == "plan":
        pts.append((first["floor"], at(first, first["u"], True)))
    else:
        pts.append((first["floor_from"], first["at"]))

    for prev, nxt in zip(steps, steps[1:]):
        if prev["kind"] == "plan" and nxt["kind"] == "plan":
            node = prev["v"]
            if abs(_cross(prev["d"], nxt["d"])) < 1e-9:
                pts.append((prev["floor"], at(prev, node, True)))
                pts.append((nxt["floor"], at(nxt, node, True)))
            else:
                corner = (node[0] + prev["a"] * prev["n"][0] + nxt["a"] * nxt["n"][0],
                          node[1] + prev["a"] * prev["n"][1] + nxt["a"] * nxt["n"][1])
                pts.append((prev["floor"], corner))
        elif prev["kind"] == "plan":
            pts.append((prev["floor"], at(prev, prev["v"], True)))
        elif nxt["kind"] == "plan":
            pts.append((nxt["floor"], at(nxt, nxt["u"], True)))

    last = steps[-1]
    if last["kind"] == "plan":
        pts.append((last["floor"], at(last, last["v"], True)))
    else:
        pts.append((last["floor_to"], last["at"]))
    return _tidy(pts)


def _tidy(pts: list[PolyPoint]) -> list[PolyPoint]:
    """Bỏ điểm trùng và điểm thẳng hàng trên cùng một tầng. Làm tròn 6 chữ số để so sánh ổn định."""
    clean: list[PolyPoint] = []
    for floor, (x, y) in pts:
        p = (round(x, 6) + 0.0, round(y, 6) + 0.0)
        if clean and clean[-1][0] == floor and abs(clean[-1][1][0] - p[0]) < 1e-6 and abs(clean[-1][1][1] - p[1]) < 1e-6:
            continue
        clean.append((floor, p))
    out: list[PolyPoint] = []
    for i, (floor, p) in enumerate(clean):
        if 0 < i < len(clean) - 1 and clean[i - 1][0] == floor == clean[i + 1][0]:
            a = clean[i - 1][1]
            b = clean[i + 1][1]
            cross = (p[0] - a[0]) * (b[1] - a[1]) - (p[1] - a[1]) * (b[0] - a[0])
            if abs(cross) < 1e-6:
                continue
        out.append((floor, p))
    return out


def build_polylines(paths: Mapping[str, Sequence[NodeKey]], spacing_mm: float) -> dict[str, list[PolyPoint]]:
    """Polyline cho từng tuyến, đã tách làn. paths: mã tuyến -> danh sách nút (mã tầng, x, y)."""
    offsets = _assign_lanes(paths, spacing_mm)
    out: dict[str, list[PolyPoint]] = {}
    for run_id in sorted(paths):
        steps = _steps(paths[run_id])
        out[run_id] = _points(run_id, steps, paths[run_id], offsets)
    return out


def polyline_length_mm(points: Sequence[PolyPoint]) -> float:
    """Tổng độ dài các đoạn nằm trên cùng một tầng (mm). Đoạn đổi tầng không tính ở đây."""
    total = 0.0
    for (fa, p), (fb, q) in zip(points, points[1:]):
        if fa == fb:
            total += math.hypot(q[0] - p[0], q[1] - p[1])
    return total


def _segments(points: Sequence[PolyPoint]):
    for (fa, p), (fb, q) in zip(points, points[1:]):
        if fa == fb and p != q:
            yield fa, p, q


def _proper_cross(a, b, c, d) -> bool:
    """Hai đoạn cắt nhau ở điểm trong của cả hai (không tính chạm đầu mút)."""
    o1 = _cross((b[0] - a[0], b[1] - a[1]), (c[0] - a[0], c[1] - a[1]))
    o2 = _cross((b[0] - a[0], b[1] - a[1]), (d[0] - a[0], d[1] - a[1]))
    o3 = _cross((d[0] - c[0], d[1] - c[1]), (a[0] - c[0], a[1] - c[1]))
    o4 = _cross((d[0] - c[0], d[1] - c[1]), (b[0] - c[0], b[1] - c[1]))
    return o1 * o2 < -1e-9 and o3 * o4 < -1e-9


def count_crossings(polylines: Mapping[str, Sequence[PolyPoint]]) -> dict[tuple[str, str], int]:
    """Số giao cắt giữa từng cặp tuyến khác nhau (chỉ tính cặp có giao cắt)."""
    segs = {rid: list(_segments(pts)) for rid, pts in polylines.items()}
    ids = sorted(segs)
    result: dict[tuple[str, str], int] = {}
    for i, a_id in enumerate(ids):
        for b_id in ids[i + 1:]:
            n = 0
            for fa, p, q in segs[a_id]:
                for fb, r, s in segs[b_id]:
                    if fa == fb and _proper_cross(p, q, r, s):
                        n += 1
            if n:
                result[(a_id, b_id)] = n
    return result


def label_hits(points: Sequence[PolyPoint], boxes: Mapping[str, Iterable]) -> list[str]:
    """Tên các nhãn mà polyline đi đè lên (thứ tự xuất hiện, không lặp)."""
    hits: list[str] = []
    for floor, p, q in _segments(points):
        for name, rect in boxes.get(floor, []):
            if name not in hits and segment_hits_rect((p, q), rect):
                hits.append(name)
    return hits
