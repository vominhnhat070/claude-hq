"""Nối các đoạn tường thẳng hàng bị đứt bởi khe nhỏ thành một tường liền.

Bản vẽ thật hay vẽ một bức tường thành nhiều hình chữ nhật cách nhau vài chục đến vài trăm mm (trụ, khe co giãn,
đầu vách kính). Nếu giữ nguyên, bước dựng phòng thấy tường "rách" và đếm sai số tường. Chỉ nối tường nằm ngang
hoặc đứng, cùng đường tim và cùng độ dày. Khe lớn hơn MERGE_GAP_MM giữ nguyên vì đó là cửa hoặc lối đi.
"""

from __future__ import annotations

from collections.abc import Sequence

MERGE_GAP_MM = 300.0  # khe tối đa được nối (giả định, ghi trong ASSUMPTIONS.md mục 8); cửa đi nhỏ nhất ~600 mm
COORD_TOL_MM = 5.0  # hai đoạn cùng đường tim khi lệch nhau không quá mức này
THICK_TOL_MM = 30.0  # hai đoạn cùng độ dày khi lệch nhau không quá mức này


def _cluster(items: list[tuple], key, tol: float) -> list[list[tuple]]:
    """Gom các phần tử đã sắp theo key thành cụm, hai phần tử liên tiếp cách nhau không quá tol."""
    groups: list[list[tuple]] = []
    for item in sorted(items, key=key):
        if groups and key(item) - key(groups[-1][-1]) <= tol:
            groups[-1].append(item)
        else:
            groups.append([item])
    return groups


def _merge_run(orient: str, coord: float, pieces: list[tuple]) -> list[dict]:
    """pieces: (start, end, wall) đã cùng đường tim và độ dày. Trả danh sách tường sau khi nối theo khe."""
    pieces = sorted(pieces, key=lambda p: p[0])
    runs: list[list[tuple]] = []
    for piece in pieces:
        if runs and piece[0] - max(p[1] for p in runs[-1]) <= MERGE_GAP_MM:
            runs[-1].append(piece)
        else:
            runs.append([piece])
    out = []
    for run in runs:
        start = min(p[0] for p in run)
        end = max(p[1] for p in run)
        walls = [p[2] for p in run]
        total = sum(max(p[1] - p[0], 1.0) for p in run)
        thickness = sum(w["thickness_mm"] * max(p[1] - p[0], 1.0) for p, w in zip(run, walls)) / total
        merged = dict(walls[0])
        if orient == "h":
            merged["p1"], merged["p2"] = [start, coord], [end, coord]
        else:
            merged["p1"], merged["p2"] = [coord, start], [coord, end]
        merged["thickness_mm"] = round(thickness, 1)
        merged["confidence"] = min(w["confidence"] for w in walls)
        merged["needs_confirmation"] = any(w["needs_confirmation"] for w in walls)
        merged["assumed_fields"] = sorted({f for w in walls for f in w["assumed_fields"]})
        out.append(merged)
    return out


def merge_collinear(walls: Sequence[dict]) -> list[dict]:
    """Nối tường thẳng hàng, cùng độ dày, khe không quá MERGE_GAP_MM. Tường xiên giữ nguyên. Không đổi dữ liệu vào."""
    horizontal: list[tuple] = []
    vertical: list[tuple] = []
    other: list[dict] = []
    for wall in walls:
        (x1, y1), (x2, y2) = wall["p1"], wall["p2"]
        if abs(y1 - y2) <= COORD_TOL_MM and abs(x1 - x2) > COORD_TOL_MM:
            horizontal.append(((y1 + y2) / 2, wall["thickness_mm"], min(x1, x2), max(x1, x2), wall))
        elif abs(x1 - x2) <= COORD_TOL_MM and abs(y1 - y2) > COORD_TOL_MM:
            vertical.append(((x1 + x2) / 2, wall["thickness_mm"], min(y1, y2), max(y1, y2), wall))
        else:
            other.append(wall)
    merged: list[dict] = []
    for orient, items in (("h", horizontal), ("v", vertical)):
        for line in _cluster(items, key=lambda it: it[0], tol=COORD_TOL_MM):
            coord = sum(it[0] for it in line) / len(line)
            for material in sorted({it[4].get("material", "") for it in line}):  # không gộp vách kính với tường gạch
                same_material = [it for it in line if it[4].get("material", "") == material]
                for same in _cluster(same_material, key=lambda it: it[1], tol=THICK_TOL_MM):
                    merged.extend(_merge_run(orient, coord, [(it[2], it[3], it[4]) for it in same]))
    return other + merged
