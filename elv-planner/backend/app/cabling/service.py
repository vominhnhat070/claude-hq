"""Ghép toàn bộ tính toán cáp: tuyến hình sao từ rack, chiều dài, TIA, thùng, vật tư. Thuần tính toán, không ghi gì.

Đầu vào: mặt bằng (plan), thiết kế đã lưu (design.devices, design.cable_runs để giữ sửa tay), biểu mẫu đã lưu.
Đầu ra: dict theo hợp đồng API (xem DATA.md mục 12).
"""

from __future__ import annotations

import copy
import math
from collections.abc import Mapping

from app.analysis.room_types import OUTDOOR_TYPES
from app.design import geometry as g
from app.design.context import floors_of
from app.cabling import bins as bins_mod
from app.cabling import bom as bom_mod
from app.cabling import graph as graph_mod
from app.cabling import lengths as len_mod
from app.cabling import routes as routes_mod
from app.cabling import tia as tia_mod
from app.validation import RULES

LIMIT_M = float(RULES["tia"]["max_channel_m"]["value"])
EDITABLE = ("horizontal_mm", "vertical_mm", "slack_mm")
LANE_SPACING_MM = float(RULES["cable"]["lane_spacing_mm"]["value"])
LABEL_BOX = RULES["cable"]["label_box_mm"]["value"]
RETENTION_DEFAULT = int(RULES["storage"]["retention_days"]["value"])
BITRATE_DEFAULT = float(RULES["storage"]["bitrate_mbps"]["value"])
WASTE_PCT = float(RULES["cable"]["waste_pct"]["value"])
TIA_STATUS_MAP = {"ok": "dat_chuan", "warning": "canh_bao"}
OVERRIDE_MAX_MM = 1_000_000.0
# Khi định tuyến, hộp nhãn tên phòng được nới thêm lề này để tuyến (và làn lệch của nó) tránh đè chữ.
# Chỉ ảnh hưởng việc chọn đường. Việc đếm đè nhãn vẫn dùng hộp gốc.
ROUTE_LABEL_MARGIN_MM = 150.0


class CablingError(Exception):
    """Dữ liệu không đủ để tính cáp. Thông báo tiếng Việt, API trả 409."""


class OverrideError(ValueError):
    """Giá trị sửa tay không hợp lệ hoặc tuyến không tồn tại. API trả 422."""


def run_id_of(device_id: str) -> str:
    return f"RUN-{device_id}"


def stored_overrides(design: Mapping | None) -> dict[str, dict[str, float]]:
    """Giá trị sửa tay đã lưu trong design.cable_runs (theo manual_fields)."""
    out: dict[str, dict[str, float]] = {}
    for run in (design or {}).get("cable_runs", []) or []:
        fields = run.get("manual_fields") or []
        if fields:
            out[run["id"]] = {f: float(run[f]) for f in fields if f in run}
    return out


def _check_overrides(overrides: Mapping[str, Mapping], valid_ids: set[str]) -> dict[str, dict[str, float]]:
    clean: dict[str, dict[str, float]] = {}
    for run_id, values in overrides.items():
        if run_id not in valid_ids:
            raise OverrideError(f"Không có tuyến '{run_id}' trong thiết kế.")
        if not isinstance(values, Mapping) or not values:
            raise OverrideError(f"Tuyến '{run_id}' không có giá trị sửa.")
        row: dict[str, float] = {}
        for field, value in values.items():
            if field not in EDITABLE:
                raise OverrideError(f"Trường '{field}' không được sửa tay.")
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise OverrideError(f"Giá trị '{field}' của tuyến '{run_id}' không phải số.")
            if value < 0 or value > OVERRIDE_MAX_MM:
                raise OverrideError(f"Giá trị '{field}' của tuyến '{run_id}' nằm ngoài khoảng 0 đến 1 000 000 mm.")
            row[field] = float(value)
        clean[run_id] = row
    return clean


def _ceiling_mm(plan: dict, form_inputs: Mapping | None) -> tuple[float, bool]:
    form_value = ((form_inputs or {}).get("ceiling_height_mm") or {}).get("value")
    if form_value is not None:
        return float(form_value), True
    return float(plan["project"]["ceiling_height_mm"]), False


def _label_boxes(plan: dict) -> dict[str, list]:
    """Hộp nhãn tên phòng theo tầng: kích thước theo số ký tự, đặt ở tâm phòng."""
    out: dict[str, list] = {}
    char_w = float(LABEL_BOX["char_width"])
    height = float(LABEL_BOX["height"])
    min_w = float(LABEL_BOX["min_width"])
    for fl in plan["floors"]:
        boxes = []
        for room in fl["rooms"]:
            cx, cy = g.centroid(room["polygon"])
            width = max(min_w, char_w * len(room["name"]))
            boxes.append((room["name"], (cx - width / 2, cy - height / 2, cx + width / 2, cy + height / 2)))
        out[fl["id"]] = boxes
    return out


def _outdoor_room_ids(plan: dict) -> set[str]:
    return {r["id"] for fl in plan["floors"] for r in fl["rooms"] if r["type"] in OUTDOOR_TYPES}


def _edge_key(a, b) -> str:
    (fa, xa, ya), (fb, xb, yb) = a, b
    return f"{fa}:{xa:g},{ya:g}-{xb:g},{yb:g}"


def _route_plan(plan: dict, devices: list[dict], rack: dict, trays: list[dict] | None = None):
    anchors = [(rack["floor_id"], (rack["x"], rack["y"]))]
    anchors += [(d["floor_id"], (d["x"], d["y"])) for d in devices]
    labels = _label_boxes(plan)
    margin = ROUTE_LABEL_MARGIN_MM
    route_labels = {fid: [(name, (x0 - margin, y0 - margin, x1 + margin, y1 + margin))
                          for name, (x0, y0, x1, y1) in boxes] for fid, boxes in labels.items()}
    graph = graph_mod.build_graph(plan, anchors, label_boxes=route_labels, trays=trays)
    src = (rack["floor_id"], round(float(rack["x"]), 3), round(float(rack["y"]), 3))
    paths = {}
    for d in devices:
        dst = (d["floor_id"], round(float(d["x"]), 3), round(float(d["y"]), 3))
        paths[d["id"]] = graph.route(src, dst)
    return graph, paths, labels


def compute_cabling(plan: dict, design: Mapping, form_inputs: Mapping | None,
                    overrides: Mapping[str, Mapping] | None = None, trays: list[dict] | None = None,
                    lanes: bool = True) -> dict:
    """trays: máng cáp đã vẽ trong bản vẽ ([{floor_id, points}]). Có máng thì dây đi theo máng (xem graph.build_graph).
    lanes=False: không tách làn song song, các tuyến đi chung đường trùng lên nhau (dùng để vẽ DXF cho gọn)."""
    devices_all = list(design.get("devices") or [])
    if not devices_all:
        raise CablingError("Chưa có thiết bị để đi cáp. Hãy đề xuất và lưu thiết bị trước.")
    racks = [d for d in devices_all if d.get("type") == "rack"]
    if not racks:
        raise CablingError("Chưa có rack. Cáp cần điểm kết thúc ở rack.")
    rack = racks[0]
    devices = [d for d in devices_all if d.get("type") != "rack"]
    if not devices:
        raise CablingError("Chưa có thiết bị camera hoặc wifi để đi cáp.")

    plan, assumed_risers = _assume_risers(plan, devices, rack)
    valid_ids = {run_id_of(d["id"]) for d in devices}
    merged = {k: dict(v) for k, v in stored_overrides(design).items() if k in valid_ids}
    for run_id, values in _check_overrides(overrides or {}, valid_ids).items():
        merged.setdefault(run_id, {}).update(values)

    ceiling, ceiling_from_form = _ceiling_mm(plan, form_inputs)
    rack_h = len_mod.DEFAULT_RACK_HEIGHT_MM
    graph, paths, labels = _route_plan(plan, devices, rack, trays)
    found = {d_id: p for d_id, p in paths.items() if p is not None}
    polylines = routes_mod.build_polylines(found, LANE_SPACING_MM if lanes else 0.0) if found else {}

    elev = {fl["id"]: float(fl["elevation_mm"]) for fl in plan["floors"]}
    runs: list[dict] = []
    run_paths: dict[str, list] = {}
    edge_users: dict[str, tuple[float, int]] = {}
    edge_members: dict[str, list[str]] = {}
    poly_by_run: dict[str, list] = {}
    for d in devices:
        rid = run_id_of(d["id"])
        path = paths[d["id"]]
        base = {"id": rid, "code": f"CAT6-{d['id']}", "device_id": d["id"], "device_code": d.get("code", d["id"]),
                "device_type": d["type"], "floor_id": d["floor_id"], "to_device_id": rack["id"],
                "color": routes_mod.run_color(d["type"]), "waste_pct": WASTE_PCT, "assumed_fields": []}
        if path is None:
            base.update(_unreachable_run(d, rack, _unreachable_reason(plan, d, rack)))
            runs.append(base)
            continue
        pts = polylines[d["id"]]
        horizontal = routes_mod.polyline_length_mm(pts)
        _, vertical_extra = graph.path_lengths(path)
        lengths = len_mod.run_lengths(horizontal, d["type"], ceiling, rack_h, elevation_mm=vertical_extra)
        base.update(_run_numbers(lengths, merged.get(rid, {})))
        base["manual_fields"] = sorted(merged.get(rid, {}).keys())
        run_paths[rid] = path
        poly_by_run[rid] = pts
        base["polyline_mm"] = [{"floor_id": f, "point": [p[0], p[1]]} for f, p in pts]
        base["polyline"] = [[p[0], p[1]] for _, p in pts]
        base["polyline_floors"] = [f for f, _ in pts]
        base["_elev_mm"] = vertical_extra
        for a, b in zip(path, path[1:]):
            if a[0] == b[0]:
                key = _edge_key(*sorted((a, b)))
                length = math.hypot(b[1] - a[1], b[2] - a[2])
                edge_users[key] = (length, edge_users.get(key, (length, 0))[1] + 1)
                edge_members.setdefault(key, []).append(rid)
        runs.append(base)

    # Giao cắt, đè nhãn.
    crossings = routes_mod.count_crossings(poly_by_run)
    per_run_cross = {rid: 0 for rid in poly_by_run}
    for (a, b), n in crossings.items():
        per_run_cross[a] += n
        per_run_cross[b] += n
    for run in runs:
        if run["id"] in poly_by_run:
            run["label_hits"] = routes_mod.label_hits(poly_by_run[run["id"]], labels)
            run["crossings"] = per_run_cross[run["id"]]
        else:
            run["label_hits"] = []
            run["crossings"] = 0

    # Ống luồn và máng theo đoạn trục chính.
    infra = tia_mod.infrastructure(
        edge_users, cable_mm=tia_mod.CAT6_MM,
        conduit_sizes=tia_mod.CONDUIT_SIZES_MM, conduit_max_fill_pct=tia_mod.CONDUIT_MAX_FILL,
        tray_sizes=tia_mod.TRAY_SIZES_MM, tray_max_fill_pct=tia_mod.TRAY_MAX_FILL,
    )
    infra_bad_edges = {e["ref"] for e in infra["errors"]}

    # TIA theo tổng có hao hụt.
    tia_errors, tia_warnings, warnings = [], [], []
    for item in assumed_risers:
        warnings.append({
            "code": "gia_dinh_truc_dung", "severity": "warning", "ref": item["floor_id"],
            "message": f"{item['floor_name']} không có trục đứng hoặc cầu thang nối tới {item['rack_floor_name']} "
                       "(tầng đặt rack). Đã giả định một trục đứng cùng vị trí tương đối với rack để dây đi lên được. "
                       "Hãy xác nhận hoặc khai báo trục đứng thật trong mặt bằng.",
        })
    for run in runs:
        if run["tia_status"] == "khong_co_duong":
            tia_errors.append({"code": "khong_co_duong", "message": run["tia"]["message"], "ref": run["id"]})
            continue
        if any(e in infra_bad_edges for e in run_edges(run, run_paths)):
            run["tia_status"] = "loi_khac"
            run["tia"] = {"status": "error", "code": "thieu_ong_mang",
                          "message": "Tuyến đi qua đoạn trục không có ống hoặc máng đạt lấp đầy."}
            tia_errors.append({"code": "thieu_ong_mang", "message": run["tia"]["message"], "ref": run["id"]})
        elif run["tia"]["status"] == "error":
            tia_errors.append({"code": run["tia"]["code"], "message": run["tia"]["message"], "ref": run["id"]})
        elif run["tia"]["status"] == "warning":
            tia_warnings.append({"code": "gan_nguong", "message": run["tia"]["message"], "ref": run["id"]})
    tia_errors += infra["errors"]

    # Thùng 305 m.
    packable = [(r["id"], r["total_m"]) for r in runs if r["id"] in run_paths]
    bin_out = _pack(runs, packable, tia_errors)

    cross_list = sorted(crossings.items())
    if cross_list:
        pairs = "; ".join(f"{a} và {b} ({n})" for (a, b), n in cross_list[:5])
        warnings.append({"code": "giao_cat", "severity": "warning",
                         "message": f"{sum(crossings.values())} giao cắt tuyến-tuyến: {pairs}.", "ref": None})
    hits = [r["id"] for r in runs if r.get("label_hits")]
    if hits:
        warnings.append({"code": "de_nhan", "severity": "warning",
                         "message": f"{len(hits)} tuyến đè lên tên phòng trên bản vẽ.", "ref": None})
    for e in tia_errors:
        warnings.append({"code": e["code"], "severity": "error", "message": e["message"], "ref": e["ref"]})
    for w in tia_warnings:
        warnings.append({"code": w["code"], "severity": "warning", "message": w["message"], "ref": w["ref"]})

    # Vật tư.
    counts = {"camera_dome": 0, "camera_body": 0, "ap": 0}
    outdoor_ids = _outdoor_room_ids(plan)
    outdoor_cams = 0
    for d in devices:
        if d["type"] in counts:
            counts[d["type"]] += 1
        if d["type"] in ("camera_dome", "camera_body") and d.get("room_id") in outdoor_ids:
            outdoor_cams += 1
    conduit_drop_m = sum(
        (r["vertical_mm"] - r.get("_elev_mm", 0.0)) / 1000.0 for r in runs if r["id"] in run_paths
    )
    conduit_m = infra["conduit_m"] + conduit_drop_m
    days = _retention_days(form_inputs)
    bom = bom_mod.build_bom(
        counts=counts, outdoor_cameras=outdoor_cams, runs=len(runs), conduit_m=round(conduit_m, 3),
        bins_count=len(bin_out), bin_length_m=bins_mod.BIN_M, days=days, bitrate_mbps=BITRATE_DEFAULT,
        waste_pct=WASTE_PCT, tray_m=infra["tray_m"],
    )

    for run in runs:
        run.pop("_elev_mm", None)
        run["tia_message"] = run["tia"]["message"]
        run["tia_status"] = run.get("tia_status") or TIA_STATUS_MAP.get(run["tia"]["status"], "loi_khac")
    power = tia_mod.power_clearance({}, power_segments=None)
    reachable = [r for r in runs if r["id"] in run_paths]
    longest = max(reachable, key=lambda r: r["total_m"], default=None)
    total_cable = round(sum(r["total_m"] for r in reachable), 1)
    summary = {
        "cameras": counts["camera_dome"] + counts["camera_body"],
        "aps": counts["ap"],
        "runs": len(runs),
        "total_cable_m": total_cable,
        "longest_m": longest["total_m"] if longest else 0.0,
        "limit_m": LIMIT_M,
    }
    assumptions = _assumptions(ceiling, ceiling_from_form, rack_h, days, power)
    if assumed_risers:
        assumptions.append("Mặt bằng thiếu trục đứng hoặc cầu thang nối các tầng: giả định trục đứng cùng vị trí "
                           "tương đối với rack (cần xác nhận). Chiều dài dây giữa các tầng là ước tính.")
    return {
        "runs": runs,
        "bins": bin_out,
        "bom": bom,
        "tia": {
            "ok": not tia_errors,
            "errors": tia_errors,
            "warnings": tia_warnings,
            "longest": ({"run_id": longest["id"], "length_m": longest["total_m"], "limit_m": LIMIT_M}
                        if longest else None),
            "power": power,
        },
        "infrastructure": {"segments": infra["segments"], "conduit_m": infra["conduit_m"],
                           "tray_m": infra["tray_m"]},
        "summary": summary,
        "warnings": warnings,
        "assumptions": assumptions,
    }


def run_edges(run: dict, run_paths: Mapping[str, list]) -> list[str]:
    path = run_paths.get(run["id"], [])
    return [_edge_key(*sorted((a, b))) for a, b in zip(path, path[1:]) if a[0] == b[0]]


def _floor_bbox_min(floor: dict) -> tuple[float, float]:
    pts = [p for r in floor.get("rooms", []) for p in r["polygon"]]
    if not pts:
        return (0.0, 0.0)
    return (min(p[0] for p in pts), min(p[1] for p in pts))


def _point_in_floor(floor: dict, p) -> bool:
    return any(g.point_in_polygon(p, r["polygon"], boundary=True) for r in floor.get("rooms", []))


def _relative_point(src_floor: dict, p, dst_floor: dict) -> tuple[float, float]:
    """Điểm ở dst_floor có cùng vị trí tương đối (so với góc dưới-trái mặt bằng) như p ở src_floor, đã kéo vào phòng.
    Các tầng vẽ cạnh nhau nên tọa độ lệch nhau, chỉ vị trí tương đối là so sánh được."""
    ox, oy = _floor_bbox_min(src_floor)
    tx, ty = _floor_bbox_min(dst_floor)
    cand = (float(p[0]) - ox + tx, float(p[1]) - oy + ty)
    rooms = dst_floor.get("rooms", [])
    if not rooms or _point_in_floor(dst_floor, cand):
        return cand
    nearest = min(rooms, key=lambda r: g.dist_to_boundary(cand, r["polygon"]))
    inner = g.interior_point(nearest["polygon"])
    return (float(inner[0]), float(inner[1]))


def _assume_risers(plan: dict, devices: list[dict], rack: dict) -> tuple[dict, list[dict]]:
    """Nhiều tầng mà tầng có thiết bị không nối được tới tầng đặt rack (không trục đứng, không cầu thang) thì giả định
    một trục đứng cho mỗi tầng đó, đặt cùng vị trí tương đối với rack. Là giả định cần xác nhận, trả kèm danh sách
    để báo người dùng. Trả (mặt bằng đã thêm trục, danh sách) hoặc (mặt bằng gốc, []) khi không cần. Không sửa plan gốc."""
    floors = {f["id"]: f for f in plan["floors"]}
    rack_floor = rack["floor_id"]
    if len(floors) < 2 or rack_floor not in floors:
        return plan, []
    parent = {fid: fid for fid in floors}

    def find(a: str) -> str:
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def union(a: str, b: str) -> None:
        parent[find(a)] = find(b)

    for f in plan["floors"]:
        for riser in f.get("risers", []):
            ids = [t for t in riser["through_floor_ids"] if t in floors]
            for t in ids[1:]:
                union(ids[0], t)
        for stair in f.get("stairs", []):
            if stair.get("to_floor_id") in floors:
                union(f["id"], stair["to_floor_id"])
    need = sorted({d["floor_id"] for d in devices if d["floor_id"] in floors and find(d["floor_id"]) != find(rack_floor)})
    if not need:
        return plan, []
    new_plan = copy.deepcopy(plan)
    new_floors = {f["id"]: f for f in new_plan["floors"]}
    rack_point = (float(rack["x"]), float(rack["y"]))
    info = []
    for n, fid in enumerate(need, start=1):
        spots = {rack_floor: rack_point, fid: _relative_point(floors[rack_floor], rack_point, floors[fid])}
        for t, (x, y) in spots.items():
            new_floors[t].setdefault("risers", []).append({
                "id": f"TD-GD{n}", "kind": "truc_cap_dung", "position_mm": [x - 250.0, y - 250.0],
                "size_mm": [500.0, 500.0], "through_floor_ids": [rack_floor, fid], "confidence": 0.5,
                "assumed_fields": ["position_mm", "through_floor_ids"],
            })
        info.append({"floor_id": fid, "floor_name": floors[fid].get("name", fid),
                     "rack_floor_name": floors[rack_floor].get("name", rack_floor), "point": spots[fid]})
    return new_plan, info


def _unreachable_reason(plan: dict, d: dict, rack: dict) -> str:
    """Lý do cụ thể một thiết bị không có đường tới rack, để người dùng biết sửa chỗ nào."""
    by_id = {f.id: f for f in floors_of(plan)}
    floor = by_id.get(d["floor_id"])
    if floor is None:
        return f"Thiết bị '{d['id']}' ở tầng không có trong mặt bằng."
    if floor.room_at((float(d["x"]), float(d["y"]))) is None:
        return f"Thiết bị '{d['id']}' nằm ngoài mọi phòng (tầng {floor.name}). Hãy đặt lại vào trong phòng."
    rack_floor = by_id.get(rack["floor_id"])
    if rack_floor is not None and rack_floor.room_at((float(rack["x"]), float(rack["y"]))) is None:
        return f"Tủ rack nằm ngoài mọi phòng (tầng {rack_floor.name}). Hãy đặt lại rack vào trong phòng."
    return (f"Không tìm được đường đi cáp tới '{d['id']}': phòng của thiết bị không thông tới phòng đặt rack qua cửa "
            f"hoặc khe tường hẹp (tối đa {int(graph_mod.WALL_GAP_MAX_MM)} mm). Kiểm tra cửa và tường ở giữa.")


def _unreachable_run(d: dict, rack: dict, message: str) -> dict:
    """Tuyến không tìm được đường: giữ chỗ để lưu, không tính chiều dài, báo lỗi rõ."""
    endpoints = [{"floor_id": rack["floor_id"], "point": [rack["x"], rack["y"]]},
                 {"floor_id": d["floor_id"], "point": [d["x"], d["y"]]}]
    return {
        "horizontal_mm": 0.0, "vertical_mm": 0.0, "slack_mm": 0.0, "spare_mm": 0.0, "total_mm": 0.0, "total_m": 0.0,
        "polyline_mm": endpoints, "polyline": [], "polyline_floors": [], "manual_fields": [],
        "tia_status": "khong_co_duong",
        "tia": {"status": "error", "code": "khong_co_duong", "message": message},
        "bin_id": None, "bin": None, "label_hits": [], "crossings": 0,
    }


def _run_numbers(lengths: dict, manual: Mapping[str, float]) -> dict:
    h = float(manual.get("horizontal_mm", lengths["horizontal_mm"]))
    v = float(manual.get("vertical_mm", lengths["vertical_mm"]))
    s = float(manual.get("slack_mm", lengths["slack_mm"]))
    total_mm, total_m = len_mod.recompute_total(h, v, s, WASTE_PCT)
    status = tia_mod.run_tia_status(total_m)
    return {
        "horizontal_mm": h, "vertical_mm": v, "slack_mm": s, "spare_mm": s, "total_mm": total_mm, "total_m": total_m,
        "tia_status": TIA_STATUS_MAP.get(status["status"], "vuot_90m" if status["code"] == "vuot_90m" else "loi_khac"),
        "tia": status,
    }


def _pack(runs: list[dict], packable: list[tuple[str, float]], tia_errors: list[dict]) -> list[dict]:
    if not packable:
        return []
    try:
        packed = bins_mod.pack_bins(packable)
    except bins_mod.CableTooLong as exc:
        tia_errors.append({"code": "thung_qua_dai", "message": str(exc), "ref": exc.run_id})
        packable = [(rid, m) for rid, m in packable if rid != exc.run_id]
        return _pack(runs, packable, tia_errors)
    by_id = {r["id"]: r for r in runs}
    out = []
    for b in packed["bins"]:
        bin_id = f"BIN-{b['index']:02d}"
        used_m = sum(r["length_m"] for r in b["runs"])
        out.append({
            "id": bin_id, "index": b["index"], "length_mm": bins_mod.BIN_M * 1000.0,
            "cut_runs": [r["run_id"] for r in b["runs"]],
            "used_mm": round(used_m * 1000.0, 3),
            "remaining_mm": round((bins_mod.BIN_M - used_m) * 1000.0, 3),
            "remaining_m": b["remaining_m"],
            "runs": [{"run_id": r["run_id"], "length_m": r["length_m"]} for r in b["runs"]],
        })
        for r in b["runs"]:
            by_id[r["run_id"]]["bin_id"] = bin_id
            by_id[r["run_id"]]["bin"] = {"index": b["index"], "offset_m": r["offset_m"]}
    return out


def _retention_days(form_inputs: Mapping | None) -> int:
    value = ((form_inputs or {}).get("retention_days") or {}).get("value")
    return int(value) if value is not None else RETENTION_DEFAULT


def _assumptions(ceiling: float, from_form: bool, rack_h: float, days: int, power: dict) -> list[str]:
    source = "biểu mẫu" if from_form else "mặt bằng"
    return [
        "Tuyến hình sao: mỗi thiết bị một sợi Cat6 riêng về rack, không nối tiếp.",
        "Đường đi trên trần theo lưới Manhattan. Đi qua cửa đi là không phạt. Xuyên tường khác cửa bị phạt "
        "(cần khoan lỗ, phải xác nhận tại hiện trường). Trục đứng và cầu thang nối các tầng.",
        f"Chiều dài ngang đo theo polyline trên bản vẽ (mm đổi sang m). Cao trần {ceiling:g} mm (lấy từ {source}). "
        f"Cao rack {rack_h:g} mm (giả định, rules).",
        "Lên/xuống = trần tới thiết bị (0,3 m dome và AP, 0,6 m camera thân) + (trần - cao rack) + chênh cao tầng.",
        "Dự phòng: 3 m tại rack + 0,5 m tại thiết bị. Hao hụt 10% áp lên tổng, làm tròn lên 0,1 m.",
        "TIA-568 kiểm tra trên TỔNG có hao hụt (bảo thủ). Permanent link ước tính = tổng tuyến. "
        "Channel ước tính = tổng + 2 dây nhảy 5 m.",
        "Làn song song cách tối đa 150 mm trên đoạn trục dùng chung (co lại ở đoạn ngắn). "
        "Số giao cắt tuyến-tuyến được báo cáo.",
        f"Cáp mạng cách cáp điện 200 mm: {power['message']} Hướng dẫn thi công: đi cách cáp điện tối thiểu 200 mm.",
        "Ống luồn D16/D20/D25 và máng: đường kính lòng trong là giả định trong rules, cần đối chiếu catalogue.",
        f"Thời gian lưu hình {days} ngày; bitrate {BITRATE_DEFAULT:g} Mbps mỗi camera (rules).",
        "Tham chiếu: TIA-568 (90 m), TIA-569 (ống, máng). TCVN 9208:2012 áp dụng cho công trình công nghiệp, "
        "nhà ở và công cộng là TCVN 9207:2012. Chưa xác minh điều khoản TCVN nào.",
    ]
