"""Đọc thiết bị ELV đã vẽ sẵn trong DXF: camera, AP wifi, ổ mạng, rack, trục đứng và máng cáp.

Nhận theo QUY ƯỚC tên (lớp và tên block, không phân biệt dấu, hoa thường), không gắn với một bản vẽ nào:
- Ổ mạng: tên chứa rj45, "o cam mang", "o mang", data, outlet. Kiểm tra TRƯỚC camera vì "ổ cắm mạng" chứa "cam".
- AP wifi: access point, wifi, wi-fi, wireless, hoặc từ riêng lẻ "ap".
- Camera: camera, cctv. Tên chứa body, bullet, than thì là camera thân, còn lại là camera dome.
- Rack: đa giác khép kín trên lớp có "rack", hoặc block có "rack" trong tên.
- Trục đứng: vòng tròn nhỏ (bán kính tối đa RISER_MAX_RADIUS_MM) trên lớp có rack, truc, riser, gieng, shaft; hoặc
  block có riser, truc dung, gieng ky thuat trong tên.
- Máng cáp: nét trên lớp có mang cap, thang cap, tray, ladder.

Mặt bằng các tầng thường vẽ cạnh nhau nên tọa độ mỗi tầng lệch nhau. Trục đứng của các tầng được ghép theo vị trí
TƯƠNG ĐỐI so với góc dưới-trái mặt bằng từng tầng (RISER_MATCH_MM), không theo tọa độ tuyệt đối.
Thiết bị nằm xa mọi mặt bằng (chú giải, bản vẽ chi tiết) bị bỏ.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

from app.analysis.room_types import fold

REACH_MM = 3000.0  # thiết bị cách mặt bằng xa hơn mức này bị bỏ (chú giải, bản vẽ chi tiết đặt ngoài)
RISER_MAX_RADIUS_MM = 700.0
RISER_MATCH_MM = 1500.0  # hai điểm đánh dấu trục đứng ở hai tầng được coi là một trục khi vị trí tương đối lệch nhỏ hơn mức này
RISER_MIN_SIZE_MM = 300.0
MAX_DEVICES = 2000
MAX_TRAYS = 500

_DATA = ("rj45", "o cam mang", "o mang", "outlet", " data ")
_AP = ("access point", "accesspoint", "wifi", "wi fi", "wireless")
_CAMERA = ("camera", "cctv")
_CAMERA_BODY = ("body", "bullet", "than")
_RACK_LAYER = ("rack",)
_RISER_LAYER = ("rack", "truc", "riser", "gieng", "shaft")
_RISER_BLOCK = ("riser", "truc dung", "gieng ky thuat")
_TRAY_LAYER = ("mang cap", "thang cap", "tray", "ladder")
_AP_WORD = re.compile(r"(^| )ap( |$)")


def _norm(text: str) -> str:
    return " " + fold(str(text or "")).replace("_", " ").replace("-", " ").replace(".", " ").replace("$", " ") + " "


def _has(text: str, keys: tuple[str, ...]) -> bool:
    return any(k in text for k in keys)


def classify_device(name: str, layer: str) -> str | None:
    """Loại thiết bị ELV theo tên block rồi tên lớp: data, ap, camera_dome, camera_body, hoặc None."""
    for text in (_norm(name), _norm(layer)):
        if _has(text, _DATA):
            return "data"
        if _has(text, _AP) or _AP_WORD.search(text):
            return "ap"
        if _has(text, _CAMERA):
            return "camera_body" if _has(text, _CAMERA_BODY) else "camera_dome"
    return None


@dataclass
class ElvRaw:
    """Mục ELV thô theo tọa độ bản vẽ (mm), chưa gán tầng."""

    devices: list[tuple[str, str, float, float]] = field(default_factory=list)  # (loại, tên block, x, y)
    racks: list[tuple[float, float]] = field(default_factory=list)  # tâm tủ rack
    riser_marks: list[tuple[float, float, float]] = field(default_factory=list)  # (x, y, kích thước)
    trays: list[list[tuple[float, float]]] = field(default_factory=list)

    def empty(self) -> bool:
        return not (self.devices or self.racks or self.riser_marks or self.trays)


def _pt(p, factor: float) -> tuple[float, float]:
    return (float(p[0]) * factor, float(p[1]) * factor)


def _centre(points: list[tuple[float, float]]) -> tuple[float, float]:
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return ((min(xs) + max(xs)) / 2.0, (min(ys) + max(ys)) / 2.0)


def collect(entities, factor: float) -> ElvRaw:
    """Quét thực thể (trước khi bung block) lấy mục ELV. Lỗi một thực thể không làm hỏng cả lần đọc."""
    raw = ElvRaw()
    for e in entities:
        try:
            kind = e.dxftype()
            layer = str(getattr(e.dxf, "layer", "0") or "0")
            nlayer = _norm(layer)
            if kind == "INSERT":
                name = str(e.dxf.name)
                nname = _norm(name)
                pos = _pt(e.dxf.insert, factor)
                if _has(nname, _RISER_BLOCK):
                    raw.riser_marks.append((pos[0], pos[1], RISER_MIN_SIZE_MM))
                elif "rack" in nname:
                    raw.racks.append(pos)
                else:
                    device = classify_device(name, layer)
                    if device is not None and len(raw.devices) < MAX_DEVICES:
                        raw.devices.append((device, name, pos[0], pos[1]))
            elif kind == "CIRCLE":
                radius = float(e.dxf.radius) * factor
                if _has(nlayer, _RISER_LAYER) and 0 < radius <= RISER_MAX_RADIUS_MM:
                    c = _pt(e.dxf.center, factor)
                    raw.riser_marks.append((c[0], c[1], max(RISER_MIN_SIZE_MM, 2.0 * radius)))
            elif kind in ("LWPOLYLINE", "POLYLINE", "LINE"):
                if kind == "LINE":
                    pts = [_pt(e.dxf.start, factor), _pt(e.dxf.end, factor)]
                    closed = False
                elif kind == "LWPOLYLINE":
                    pts = [_pt(p, factor) for p in e.get_points(format="xy")]
                    closed = bool(e.closed)
                else:
                    pts = [_pt(v.dxf.location, factor) for v in e.vertices]
                    closed = bool(e.is_closed)
                if len(pts) < 2:
                    continue
                if _has(nlayer, _TRAY_LAYER):
                    raw.trays.append(pts)
                elif _has(nlayer, _RACK_LAYER):
                    # Khép kín bằng cờ, hoặc vẽ quay về điểm đầu (đủ 5 điểm) mà không bật cờ khép kín.
                    returns = len(pts) >= 4 and math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) < 1.0
                    if (closed and len(pts) >= 3) or returns:
                        raw.racks.append(_centre(pts))
        except Exception:  # noqa: BLE001 - một thực thể lỗi thì bỏ qua
            continue
    return raw


def _gap(point, bbox) -> float:
    dx = max(bbox[0] - point[0], 0.0, point[0] - bbox[2])
    dy = max(bbox[1] - point[1], 0.0, point[1] - bbox[3])
    return math.hypot(dx, dy)


def _nearest(point, floors: list[dict]):
    best = min(floors, key=lambda f: _gap(point, f["bbox"]))
    return best if _gap(point, best["bbox"]) <= REACH_MM else None


def _inside(point, polygon) -> bool:
    x, y = point
    inside = False
    n = len(polygon)
    for i in range(n):
        x1, y1 = polygon[i]
        x2, y2 = polygon[(i + 1) % n]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            inside = not inside
    return inside


def _room_at(plan_floor: dict, point) -> dict | None:
    for room in plan_floor.get("rooms", []):
        if _inside(point, room["polygon"]):
            return room
    return None


def build(raw: ElvRaw, floors: list[dict], plan_floors: list[dict]) -> tuple[dict | None, dict[str, list[dict]], list[dict]]:
    """Gán mục ELV vào tầng. floors: [{"id", "bbox"}] cùng thứ tự plan_floors.

    Trả (bố trí, trục đứng theo tầng, cảnh báo). Bố trí là None khi bản vẽ không có mục ELV nào.
    """
    warnings: list[dict] = []
    if raw.empty() or not floors:
        return None, {}, warnings
    plan_by_id = {f["id"]: f for f in plan_floors}
    order = {f["id"]: i for i, f in enumerate(floors)}
    skipped = 0

    def place(kind: str, x: float, y: float, reason: str) -> dict | None:
        nonlocal skipped
        floor = _nearest((x, y), floors)
        if floor is None:
            skipped += 1
            return None
        room = _room_at(plan_by_id[floor["id"]], (x, y))
        return {
            "id": "", "code": "", "type": kind, "floor_id": floor["id"],
            "room_id": room["id"] if room else None, "room_name": room["name"] if room else None,
            "x": round(x, 1), "y": round(y, 1), "direction_deg": 0.0, "reason": reason,
            "locked": False, "assumed": False,
        }

    prefix = {"camera_dome": "CAM-D", "camera_body": "CAM-B", "ap": "AP-", "data": "DATA-"}
    placed = [p for p in (place(kind, x, y, f"Đọc từ bản vẽ (block {name})") for kind, name, x, y in raw.devices) if p]
    placed.sort(key=lambda d: (order[d["floor_id"]], d["type"], d["y"], d["x"]))
    count: dict[str, int] = {}
    devices: list[dict] = []
    outlets: list[dict] = []
    for d in placed:
        if d["type"] == "data":
            count["data"] = count.get("data", 0) + 1
            d["id"] = d["code"] = f"DATA-{count['data']:02d}"
            outlets.append(d)
        else:
            count[d["type"]] = count.get(d["type"], 0) + 1
            d["id"] = d["code"] = f"{prefix[d['type']]}{count[d['type']]:02d}"
            devices.append(d)

    rack = None
    racks = [p for p in (place("rack", x, y, "Đọc từ bản vẽ (tủ rack)") for x, y in raw.racks) if p]
    if racks:
        rack = racks[0]
        rack["id"] = rack["code"] = "RACK-01"
        if len(racks) > 1:
            warnings.append({"code": "elv_many_racks", "severity": "warning", "ref": None,
                             "message": f"Bản vẽ có {len(racks)} tủ rack, dùng tủ đầu tiên "
                                        f"(tầng {rack['floor_id']}). Kiểm tra lại."})

    risers = _group_risers(raw.riser_marks, floors, warnings)

    trays = []
    for pts in raw.trays[:MAX_TRAYS]:
        floor = _nearest(_centre(pts), floors)
        if floor is not None:
            trays.append({"floor_id": floor["id"], "points": [[round(p[0], 1), round(p[1], 1)] for p in pts]})

    if skipped:
        warnings.append({"code": "elv_outside_floor", "severity": "info", "ref": None,
                         "message": f"Bỏ {skipped} mục ELV nằm xa mọi mặt bằng (chú giải hoặc bản vẽ chi tiết)."})
    if not (devices or outlets or rack or trays or risers):
        return None, {}, warnings
    return {"devices": devices, "rack": rack, "data_outlets": outlets, "trays": trays}, risers, warnings


def _group_risers(marks, floors: list[dict], warnings: list[dict]) -> dict[str, list[dict]]:
    """Ghép các điểm đánh dấu trục đứng giữa các tầng theo vị trí tương đối so với góc dưới-trái mặt bằng."""
    groups: list[list[tuple]] = []
    for x, y, size in marks:
        floor = _nearest((x, y), floors)
        if floor is None:
            continue
        rel = (x - floor["bbox"][0], y - floor["bbox"][1])
        for group in groups:
            g_rel = group[0][2]
            if math.hypot(rel[0] - g_rel[0], rel[1] - g_rel[1]) <= RISER_MATCH_MM \
                    and all(m[0] != floor["id"] for m in group):
                group.append((floor["id"], (x, y), rel, size))
                break
        else:
            groups.append([(floor["id"], (x, y), rel, size)])
    out: dict[str, list[dict]] = {}
    seq = 0
    for group in groups:
        if len(group) < 2 and len(floors) > 1:
            warnings.append({"code": "elv_riser_single_floor", "severity": "info", "ref": group[0][0],
                             "message": "Có điểm đánh dấu trục đứng chỉ ở một tầng, không nối được các tầng. "
                                        "Cần đánh dấu trục ở cả hai tầng, cùng vị trí tương đối."})
            continue
        seq += 1
        rid = f"TD-{seq:02d}"
        through = [m[0] for m in group]
        for fid, (x, y), _rel, size in group:
            out.setdefault(fid, []).append({
                "id": rid, "kind": "truc_cap_dung",
                "position_mm": [round(x - size / 2.0, 1), round(y - size / 2.0, 1)],
                "size_mm": [round(size, 1), round(size, 1)],
                "through_floor_ids": through, "confidence": 0.8, "assumed_fields": ["size_mm"],
            })
    return out
