#!/usr/bin/env python3
"""Tạo bản vẽ mẫu cho ELV Planner.

Sinh ra:
  nha-o-1-tang.plan.json + nha-o-1-tang.dxf        (nhà ở 1 tầng, khoảng 100 m²)
  showroom-2-tang.plan.json + showroom-2-tang.dxf  (showroom 2 tầng)

Kiểm tra:
  - JSON hợp lệ với backend/app/schemas/plan.schema.json (jsonschema, draft 2020-12)
  - Tham chiếu chéo (id, tường của lỗ mở, mã loại phòng khớp rules.json, diện tích)
  - DXF đọc lại được bằng ezdxf, $INSUNITS = 4 (mm), đủ layer và đủ nhãn phòng

Dữ liệu hoàn toàn giả lập (không phải bản vẽ thật). Đơn vị: mm.
Cài đặt: pip install ezdxf jsonschema
Chạy:    python make_samples.py
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import ezdxf
from ezdxf import units as ez_units
from ezdxf.enums import TextEntityAlignment
from jsonschema import Draft202012Validator

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PLAN_SCHEMA = ROOT / "backend" / "app" / "schemas" / "plan.schema.json"
RULES_FILE = ROOT / "backend" / "app" / "config" / "rules.json"

TEXT_STYLE = "ARIAL_VN"
FLOOR_GAP_MM = 22000  # tầng sau được dịch sang phải trong DXF để không chồng lên nhau

L_WALL = "TUONG"
L_DOOR = "CUA"
L_TEXT = "CHU"
L_DIM = "KICHTHUOC"
L_SITE = "SAN"
L_STAIR = "CAU_THANG"
L_SHAFT = "TRUC_DUNG"
L_DEVICE = "THIET_BI"
LAYER_COLORS = {L_WALL: 7, L_DOOR: 3, L_TEXT: 2, L_DIM: 5, L_SITE: 8,
                L_STAIR: 4, L_SHAFT: 6, L_DEVICE: 1}
OUTDOOR_TYPES = {"cong_san", "ngoai_troi"}


# ---------------------------------------------------------------- hình học
def area_of(poly):
    s = 0.0
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        s += x1 * y2 - x2 * y1
    return abs(s) / 2 / 1_000_000  # mm² -> m²


def rect_poly(x0, y0, x1, y1):
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


def rect_of(poly):
    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    return min(xs), min(ys), max(xs), max(ys)


# ---------------------------------------------------------------- bộ dựng dữ liệu
def room(rid, name, rtype, rect, confidence=0.95, needs_confirmation=False):
    poly = rect_poly(*rect)
    return {
        "id": rid, "name": name, "type": rtype, "polygon": poly,
        "area_m2": round(area_of(poly), 2), "confidence": confidence,
        "needs_confirmation": needs_confirmation, "assumed_fields": [],
    }


def wall(wid, p1, p2, thickness, material, confidence=0.95, needs_confirmation=False):
    return {
        "id": wid, "p1": list(p1), "p2": list(p2), "thickness_mm": thickness,
        "material": material, "confidence": confidence,
        "needs_confirmation": needs_confirmation, "assumed_fields": [],
    }


def opening(oid, kind, wid, center, width, role, confidence=0.9):
    return {
        "id": oid, "kind": kind, "wall_id": wid, "center_mm": list(center),
        "width_mm": width, "role": role, "confidence": confidence, "assumed_fields": [],
    }


def dim(did, p1, p2, value, offset):
    """Trả về (json, độ lệch vẽ). Độ lệch chỉ dùng cho DXF."""
    j = {"id": did, "p1": list(p1), "p2": list(p2), "value_mm": value,
         "read": True, "confidence": 0.95, "assumed_fields": []}
    return j, offset


def stair(sid, polygon, direction, to_floor, confidence=0.9):
    return {"id": sid, "polygon": polygon, "direction_deg": direction,
            "to_floor_id": to_floor, "confidence": confidence, "assumed_fields": []}


def riser(rid, kind, position, size, through, confidence=0.9):
    return {"id": rid, "kind": kind, "position_mm": list(position), "size_mm": list(size),
            "through_floor_ids": list(through), "confidence": confidence, "assumed_fields": []}


def rack(rid, center, room_id, score, note):
    return {"id": rid, "position_mm": list(center), "room_id": room_id, "score": score,
            "note": note, "confidence": 0.85, "assumed_fields": []}


def build_floor(fid, name, elevation, rooms, walls, openings, dims,
                stairs=(), risers=(), racks=(), elevation_assumed=False):
    dims_json, offsets = [], {}
    for j, off in dims:
        dims_json.append(j)
        offsets[j["id"]] = off
    floor = {
        "id": fid, "name": name, "elevation_mm": elevation,
        "rooms": list(rooms), "walls": list(walls), "openings": list(openings),
        "dimensions": dims_json, "stairs": list(stairs), "risers": list(risers),
        "rack_candidates": list(racks),
        "assumed_fields": ["elevation_mm"] if elevation_assumed else [],
    }
    return floor, offsets


def build_house():
    rooms = [
        room("R-PN1", "Phòng ngủ 1", "phong_ngu", (0, 0, 4000, 4000)),
        room("R-PN2", "Phòng ngủ 2", "phong_ngu", (5200, 0, 10400, 4000)),
        room("R-HL", "Hành lang", "hanh_lang", (4000, 0, 5200, 9600)),
        room("R-PK", "Phòng khách", "phong_khach", (0, 4000, 4000, 9600)),
        room("R-BEP", "Bếp", "bep", (5200, 4000, 10400, 6800)),
        room("R-WC", "WC", "wc", (5200, 6800, 6800, 9600)),
        room("R-KHO", "Kho", "kho", (6800, 6800, 10400, 9600)),
        room("R-SAN", "Cổng và sân trước", "cong_san", (-2000, -5000, 12400, 0)),
    ]
    walls = [
        wall("W-01", (0, 0), (10400, 0), 200, "gach"),
        wall("W-02", (10400, 0), (10400, 9600), 200, "gach"),
        wall("W-03", (10400, 9600), (0, 9600), 200, "gach"),
        wall("W-04", (0, 9600), (0, 0), 200, "gach"),
        wall("W-05", (4000, 0), (4000, 9600), 100, "gach"),
        wall("W-06", (5200, 0), (5200, 9600), 100, "gach"),
        wall("W-07", (0, 4000), (4000, 4000), 100, "gach"),
        wall("W-08", (5200, 4000), (10400, 4000), 100, "gach"),
        wall("W-09", (5200, 6800), (10400, 6800), 100, "gach"),
        wall("W-10", (6800, 6800), (6800, 9600), 75, "vach_nhe",
             confidence=0.8, needs_confirmation=True),
    ]
    openings = [
        opening("O-01", "cua_di", "W-01", (4700, 0), 800, "chinh"),
        opening("O-02", "cua_so", "W-01", (1500, 0), 1200, "phu"),
        opening("O-03", "cua_so", "W-01", (8000, 0), 1400, "phu"),
        opening("O-04", "cua_di", "W-05", (4000, 2000), 800, "phu"),
        opening("O-05", "cua_di", "W-05", (4000, 6000), 900, "phu"),
        opening("O-06", "cua_di", "W-06", (5200, 2000), 800, "phu"),
        opening("O-07", "cua_di", "W-06", (5200, 5400), 800, "phu"),
        opening("O-08", "cua_di", "W-06", (5200, 8200), 700, "phu"),
        opening("O-09", "cua_di", "W-09", (8600, 6800), 800, "phu"),
        opening("O-10", "cua_di", "W-03", (8000, 9600), 800, "phu"),
        opening("O-11", "cua_so", "W-04", (0, 6000), 1800, "phu"),
        opening("O-12", "cua_so", "W-04", (0, 2000), 1200, "phu"),
        opening("O-13", "cua_so", "W-02", (10400, 2000), 1600, "phu"),
        opening("O-14", "cua_so", "W-02", (10400, 5400), 1200, "phu"),
        opening("O-15", "cua_so", "W-03", (2000, 9600), 1400, "phu"),
    ]
    dims = [
        dim("D-01", (0, 0), (10400, 0), 10400, -900),
        dim("D-02", (10400, 0), (10400, 9600), 9600, 900),
        dim("D-03", (0, 0), (4000, 0), 4000, -500),
        dim("D-04", (4000, 9600), (5200, 9600), 1200, 600),
        dim("D-05", (0, 0), (0, 9600), 9600, -900),
    ]
    racks = [rack("RK-01", (4600, 1400), "R-HL", 0.8,
                  "Hành lang gần cửa chính, thuận đi cáp về các camera.")]
    floor, offsets = build_floor("F1", "Tầng 1", 0, rooms, walls, openings, dims, racks=racks)
    project = {
        "id": "PRJ-NHA-O-1T", "name": "Nhà ở 1 tầng (mẫu)", "unit": "mm",
        "ceiling_height_mm": 3000, "north_deg": 0,
        "source": {"kind": "mau_tu_tao",
                   "note": "Bản vẽ mẫu tự tạo để kiểm thử. Số đo là giả định, không phải hồ sơ thật."},
        "assumed_fields": ["ceiling_height_mm", "north_deg"],
    }
    return {"schema_version": "1.0", "project": project, "floors": [floor]}, [offsets]


def build_showroom():
    f1_rooms = [
        room("T1-TN", "Thu ngân", "thu_ngan", (0, 0, 4000, 3000)),
        room("T1-KN", "Kho nhỏ", "kho", (0, 3000, 4000, 6000)),
        room("T1-CT", "Cầu thang", "cau_thang", (0, 6000, 4000, 9000)),
        room("T1-KT", "Phòng kỹ thuật", "ky_thuat", (0, 9000, 4000, 12000),
             confidence=0.6, needs_confirmation=True),
        room("T1-TB1", "Khu trưng bày 1", "trung_bay", (4000, 0, 12000, 6000)),
        room("T1-TB2", "Khu trưng bày 2", "trung_bay", (12000, 0, 16000, 6000)),
        room("T1-TB3", "Khu trưng bày 3", "trung_bay", (4000, 6000, 12000, 12000)),
        room("T1-KH", "Kho hàng", "kho", (12000, 6000, 16000, 9000)),
        room("T1-WC", "WC", "wc", (12000, 9000, 14000, 12000)),
        room("T1-HL", "Hành lang", "hanh_lang", (14000, 9000, 16000, 12000)),
    ]
    f1_walls = [
        wall("F1-W01", (0, 0), (16000, 0), 200, "gach"),
        wall("F1-W02", (16000, 0), (16000, 12000), 200, "gach"),
        wall("F1-W03", (16000, 12000), (0, 12000), 200, "gach"),
        wall("F1-W04", (0, 12000), (0, 0), 200, "gach"),
        wall("F1-W05", (4000, 0), (4000, 12000), 100, "gach"),
        wall("F1-W06", (12000, 0), (12000, 12000), 100, "gach"),
        wall("F1-W07", (0, 3000), (4000, 3000), 100, "gach"),
        wall("F1-W08", (0, 6000), (16000, 6000), 100, "gach"),
        wall("F1-W09", (0, 9000), (4000, 9000), 100, "gach"),
        wall("F1-W10", (12000, 9000), (16000, 9000), 100, "gach"),
        wall("F1-W11", (14000, 9000), (14000, 12000), 75, "vach_nhe",
             confidence=0.8, needs_confirmation=True),
    ]
    f1_openings = [
        opening("F1-O01", "cua_di", "F1-W01", (7000, 0), 1600, "chinh"),
        opening("F1-O02", "cua_so", "F1-W01", (2000, 0), 1800, "phu"),
        opening("F1-O03", "cua_so", "F1-W01", (10000, 0), 1200, "phu"),
        opening("F1-O04", "cua_so", "F1-W01", (13000, 0), 2400, "phu"),
        opening("F1-O05", "cua_so", "F1-W02", (16000, 4000), 2000, "phu"),
        opening("F1-O06", "cua_di", "F1-W05", (4000, 1500), 900, "phu"),
        opening("F1-O07", "cua_di", "F1-W05", (4000, 4500), 800, "phu"),
        opening("F1-O08", "cua_di", "F1-W05", (4000, 7500), 1000, "phu"),
        opening("F1-O09", "cua_di", "F1-W05", (4000, 10000), 900, "phu"),
        opening("F1-O10", "cua_di", "F1-W06", (12000, 3000), 1200, "phu"),
        opening("F1-O11", "cua_di", "F1-W06", (12000, 7500), 900, "phu"),
        opening("F1-O12", "cua_di", "F1-W06", (12000, 10500), 700, "phu"),
        opening("F1-O13", "cua_di", "F1-W10", (15000, 9000), 800, "phu"),
        opening("F1-O14", "cua_di", "F1-W07", (2000, 3000), 900, "phu"),
        opening("F1-O15", "cua_di", "F1-W03", (2000, 12000), 900, "phu"),
    ]
    f1_dims = [
        dim("F1-D01", (0, 0), (16000, 0), 16000, -1500),
        dim("F1-D02", (16000, 0), (16000, 12000), 12000, 1200),
        dim("F1-D03", (0, 0), (4000, 0), 4000, -700),
        dim("F1-D04", (0, 0), (0, 12000), 12000, -1200),
        dim("F1-D05", (4000, 12000), (12000, 12000), 8000, 700),
        dim("F1-D06", (12000, 0), (16000, 0), 4000, -700),
    ]
    f1_stairs = [stair("CT-01", [[400, 6300], [3000, 6300], [3000, 8700], [400, 8700]], 90, "F2")]
    f1_risers = [riser("TD-01", "gieng_ky_thuat", (3200, 8000), (800, 800), ["F1", "F2"])]
    f1_racks = [rack("RK-01", (1000, 10500), "T1-KT", 0.85,
                     "Phòng kỹ thuật tầng 1, gần cửa phụ, thuận đi cáp về các khu trưng bày.")]
    f1, f1_off = build_floor("F1", "Tầng 1", 0, f1_rooms, f1_walls, f1_openings, f1_dims,
                             stairs=f1_stairs, risers=f1_risers, racks=f1_racks)

    f2_rooms = [
        room("T2-PH", "Phòng họp", "phong_hop", (0, 0, 6000, 6000)),
        room("T2-VP1", "Văn phòng 1", "van_phong", (6000, 0, 12000, 6000)),
        room("T2-VP2", "Văn phòng 2", "van_phong", (12000, 0, 16000, 6000)),
        room("T2-CT", "Cầu thang", "cau_thang", (0, 6000, 4000, 9000)),
        room("T2-HL", "Hành lang", "hanh_lang", (4000, 6000, 16000, 9000)),
        room("T2-WC", "WC", "wc", (0, 9000, 4000, 12000)),
        room("T2-KHO", "Kho", "kho", (4000, 9000, 10000, 12000)),
        room("T2-VP3", "Văn phòng 3", "van_phong", (10000, 9000, 16000, 12000)),
    ]
    f2_walls = [
        wall("F2-W01", (0, 0), (16000, 0), 200, "gach"),
        wall("F2-W02", (16000, 0), (16000, 12000), 200, "gach"),
        wall("F2-W03", (16000, 12000), (0, 12000), 200, "gach"),
        wall("F2-W04", (0, 12000), (0, 0), 200, "gach"),
        wall("F2-W05", (6000, 0), (6000, 6000), 75, "vach_nhe", confidence=0.8, needs_confirmation=True),
        wall("F2-W06", (12000, 0), (12000, 6000), 75, "vach_nhe", confidence=0.8, needs_confirmation=True),
        wall("F2-W07", (0, 6000), (16000, 6000), 100, "gach"),
        wall("F2-W08", (4000, 6000), (4000, 12000), 100, "gach"),
        wall("F2-W09", (0, 9000), (16000, 9000), 100, "gach"),
        wall("F2-W10", (10000, 9000), (10000, 12000), 75, "vach_nhe", confidence=0.8, needs_confirmation=True),
    ]
    f2_openings = [
        opening("F2-O01", "cua_so", "F2-W01", (3000, 0), 1800, "phu"),
        opening("F2-O02", "cua_so", "F2-W01", (9000, 0), 1800, "phu"),
        opening("F2-O03", "cua_so", "F2-W01", (14000, 0), 2000, "phu"),
        opening("F2-O04", "cua_so", "F2-W02", (16000, 3000), 1800, "phu"),
        opening("F2-O05", "cua_so", "F2-W03", (13000, 12000), 1800, "phu"),
        opening("F2-O06", "cua_di", "F2-W07", (5000, 6000), 1000, "phu"),
        opening("F2-O07", "cua_di", "F2-W07", (8000, 6000), 900, "phu"),
        opening("F2-O08", "cua_di", "F2-W07", (14000, 6000), 900, "phu"),
        opening("F2-O09", "cua_di", "F2-W08", (4000, 7500), 1000, "phu"),
        opening("F2-O10", "cua_di", "F2-W09", (7000, 9000), 900, "phu"),
        opening("F2-O11", "cua_di", "F2-W09", (13000, 9000), 900, "phu"),
        opening("F2-O12", "cua_di", "F2-W09", (2000, 9000), 700, "phu"),
    ]
    f2_dims = [
        dim("F2-D01", (0, 0), (16000, 0), 16000, -1500),
        dim("F2-D02", (16000, 0), (16000, 12000), 12000, 1200),
    ]
    f2_stairs = [stair("CT-02", [[400, 6300], [3000, 6300], [3000, 8700], [400, 8700]], 270, "F1")]
    f2, f2_off = build_floor("F2", "Tầng 2", 3600, f2_rooms, f2_walls, f2_openings, f2_dims,
                             stairs=f2_stairs, elevation_assumed=True)

    project = {
        "id": "PRJ-SHOWROOM-2T", "name": "Showroom 2 tầng (mẫu)", "unit": "mm",
        "ceiling_height_mm": 3000, "north_deg": 0,
        "source": {"kind": "mau_tu_tao",
                   "note": "Bản vẽ mẫu tự tạo để kiểm thử. Số đo là giả định, không phải hồ sơ thật."},
        "assumed_fields": ["ceiling_height_mm", "north_deg"],
    }
    return {"schema_version": "1.0", "project": project, "floors": [f1, f2]}, [f1_off, f2_off]


# ---------------------------------------------------------------- kiểm tra
def load_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def check_plan(plan, rules):
    """Trả về danh sách lỗi (rỗng nếu hợp lệ)."""
    errors = []
    schema = load_json(PLAN_SCHEMA)
    validator = Draft202012Validator(schema)
    for err in sorted(validator.iter_errors(plan), key=lambda e: list(e.path)):
        errors.append(f"schema: {'/'.join(map(str, err.path))}: {err.message}")

    enum_codes = set(schema["$defs"]["roomType"]["enum"])
    rule_codes = set(rules["room_types"]["value"].keys())
    if rule_codes != enum_codes:
        errors.append(f"room_types trong rules.json khác enum: {rule_codes ^ enum_codes}")
    forbidden = set(rules["camera"]["forbidden_room_types"]["value"])
    if not forbidden <= enum_codes:
        errors.append("forbidden_room_types chứa mã không tồn tại")

    seen = set()
    floor_ids = {f["id"] for f in plan["floors"]}
    for fl in plan["floors"]:
        walls = {w["id"]: w for w in fl["walls"]}
        room_ids = {r["id"] for r in fl["rooms"]}
        for coll in ("rooms", "walls", "openings", "dimensions", "stairs", "risers", "rack_candidates"):
            for item in fl.get(coll, []):
                if item["id"] in seen:
                    errors.append(f"id trùng: {item['id']}")
                seen.add(item["id"])
        for r in fl["rooms"]:
            if abs(area_of(r["polygon"]) - r["area_m2"]) > 0.01:
                errors.append(f"area_m2 sai cho {r['id']}")
        for o in fl["openings"]:
            w = walls.get(o["wall_id"])
            if w is None:
                errors.append(f"lỗ mở {o['id']} trỏ tới tường không có: {o['wall_id']}")
                continue
            horiz = w["p1"][1] == w["p2"][1]
            k = 0 if horiz else 1
            c = w["p1"][1] if horiz else w["p1"][0]
            a, b = sorted([w["p1"][k], w["p2"][k]])
            along, cross = o["center_mm"][k], o["center_mm"][1 - k]
            if abs(cross - c) > w["thickness_mm"] / 2 + 1:
                errors.append(f"lỗ mở {o['id']} không nằm trên tường {w['id']}")
            if not (a - 1 <= along <= b + 1):
                errors.append(f"lỗ mở {o['id']} nằm ngoài đoạn tường {w['id']}")
        for s in fl["stairs"]:
            if s["to_floor_id"] not in floor_ids:
                errors.append(f"cầu thang {s['id']} trỏ tới tầng không có")
        for rk in fl["rack_candidates"]:
            if rk["room_id"] is not None and rk["room_id"] not in room_ids:
                errors.append(f"rack {rk['id']} trỏ tới phòng không có")
        for rs in fl["risers"]:
            for fid in rs["through_floor_ids"]:
                if fid not in floor_ids:
                    errors.append(f"trục {rs['id']} xuyên qua tầng không có: {fid}")
    return errors


def check_dxf(path, plan):
    doc = ezdxf.readfile(str(path))
    errs = []
    if doc.header.get("$INSUNITS") != 4:
        errs.append(f"$INSUNITS = {doc.header.get('$INSUNITS')}, cần 4 (mm)")
    layer_names = {layer.dxf.name for layer in doc.layers}
    for name in LAYER_COLORS:
        if name not in layer_names:
            errs.append(f"thiếu layer {name}")
    msp = doc.modelspace()
    texts = [e.dxf.text for e in msp.query("TEXT")]
    for fl in plan["floors"]:
        for r in fl["rooms"]:
            if r["name"] not in texts:
                errs.append(f"thiếu nhãn phòng trong DXF: {r['name']}")
    counts = {
        "tường (LWPOLYLINE)": len(msp.query(f"LWPOLYLINE[layer=='{L_WALL}']")),
        "cung cửa đi (ARC)": len(msp.query(f"ARC[layer=='{L_DOOR}']")),
        "nhãn chữ (TEXT)": len(texts),
        "đường kích thước (LINE)": len(msp.query(f"LINE[layer=='{L_DIM}']")),
    }
    return errs, counts


# ---------------------------------------------------------------- vẽ DXF
def P(horiz, s, c, dx=0.0):
    """Điểm từ (dọc trục s, vị trí c). horiz: trục s là x. dx chỉ cộng vào x."""
    return (s + dx, c) if horiz else (c + dx, s)


def wall_segments(w, openings):
    horiz = w["p1"][1] == w["p2"][1]
    k = 0 if horiz else 1
    c = w["p1"][1] if horiz else w["p1"][0]
    a, b = sorted([w["p1"][k], w["p2"][k]])
    h = w["thickness_mm"] / 2
    gaps = sorted((o["center_mm"][k] - o["width_mm"] / 2, o["center_mm"][k] + o["width_mm"] / 2)
                  for o in openings)
    segs, cur = [], a - h
    for g0, g1 in gaps:
        if g0 > cur:
            segs.append((cur, g0))
        cur = max(cur, g1)
    if b + h > cur:
        segs.append((cur, b + h))
    polys = []
    for s0, s1 in segs:
        polys.append([P(horiz, s0, c - h), P(horiz, s1, c - h),
                      P(horiz, s1, c + h), P(horiz, s0, c + h)])
    return horiz, polys


def draw_opening(msp, o, w, rooms, dx):
    horiz = w["p1"][1] == w["p2"][1]
    k = 0 if horiz else 1
    c = w["p1"][1] if horiz else w["p1"][0]
    along, wd, t = o["center_mm"][k], o["width_mm"], w["thickness_mm"]
    if o["kind"] == "cua_so":
        for off in (-t / 2, 0.0, t / 2):
            msp.add_line(P(horiz, along - wd / 2, c + off, dx), P(horiz, along + wd / 2, c + off, dx),
                         dxfattribs={"layer": L_DOOR})
        return

    d = t / 2 + 50

    def side_area(sign):
        x, y = P(horiz, along, c + sign * d)
        best = math.inf
        for r in rooms:
            x0, y0, x1, y1 = rect_of(r["polygon"])
            if x0 <= x <= x1 and y0 <= y <= y1:
                best = min(best, r["area_m2"])
        return best

    # Cánh cửa mở vào phòng nhỏ hơn bên cạnh (mặc định cho bản vẽ mẫu).
    sign = 1 if side_area(1) <= side_area(-1) else -1
    hinge = P(horiz, along - wd / 2, c, dx)
    leaf_end = P(horiz, along - wd / 2, c + sign * wd, dx)
    msp.add_line(hinge, leaf_end, dxfattribs={"layer": L_DOOR})
    theta_c = 0 if horiz else 90
    if horiz:
        theta_o = 90 if sign > 0 else -90
    else:
        theta_o = 0 if sign > 0 else 180
    start = min(theta_c, theta_o) % 360
    end = start + abs(theta_c - theta_o)
    msp.add_arc(center=hinge, radius=wd, start_angle=start, end_angle=end,
                dxfattribs={"layer": L_DOOR})


def draw_text(msp, text, pos, height, layer=L_TEXT):
    t = msp.add_text(text, dxfattribs={"height": height, "style": TEXT_STYLE, "layer": layer})
    t.set_placement(pos, align=TextEntityAlignment.MIDDLE_CENTER)


def draw_dim(msp, d, off, dx):
    p1, p2 = d["p1"], d["p2"]
    horiz = p1[1] == p2[1]
    k = 0 if horiz else 1
    c_obj = p1[1] if horiz else p1[0]
    c_line = c_obj + off
    sg = 1 if off > 0 else -1
    lo, hi = sorted([p1[k], p2[k]])
    lay = {"layer": L_DIM}
    msp.add_line(P(horiz, lo, c_line, dx), P(horiz, hi, c_line, dx), dxfattribs=lay)
    for s in (lo, hi):
        msp.add_line(P(horiz, s, c_obj, dx), P(horiz, s, c_line + sg * 150, dx), dxfattribs=lay)
        msp.add_line(P(horiz, s - 80, c_line - 80, dx), P(horiz, s + 80, c_line + 80, dx), dxfattribs=lay)
    draw_text(msp, str(int(d["value_mm"])), P(horiz, (lo + hi) / 2, c_line + sg * 220, dx), 220, L_DIM)


def draw_floor(msp, fl, dim_offsets, dx, title_y, risers):
    rooms = fl["rooms"]
    openings_by_wall = {}
    for o in fl["openings"]:
        openings_by_wall.setdefault(o["wall_id"], []).append(o)
    walls = {w["id"]: w for w in fl["walls"]}

    for w in fl["walls"]:
        _, polys = wall_segments(w, openings_by_wall.get(w["id"], []))
        for poly in polys:
            shifted = [(x + dx, y) for x, y in poly]
            msp.add_lwpolyline(shifted, close=True, dxfattribs={"layer": L_WALL})
    for o in fl["openings"]:
        draw_opening(msp, o, walls[o["wall_id"]], rooms, dx)

    for r in rooms:
        x0, y0, x1, y1 = rect_of(r["polygon"])
        if r["type"] in OUTDOOR_TYPES:
            pts = [(x + dx, y) for x, y in r["polygon"]]
            msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": L_SITE})
        cx, cy = (x0 + x1) / 2 + dx, (y0 + y1) / 2
        h = 240 if min(x1 - x0, y1 - y0) >= 2400 else 180
        draw_text(msp, r["name"], (cx, cy + h * 0.6), h)
        area_txt = f"{r['area_m2']:.1f} m²".replace(".", ",")
        draw_text(msp, area_txt, (cx, cy - h * 1.2), h * 0.8)

    for s in fl["stairs"]:
        pts = [(x + dx, y) for x, y in s["polygon"]]
        msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": L_STAIR})
        x0, y0, x1, y1 = rect_of(s["polygon"])
        yy = y0 + 275
        while yy < y1:
            msp.add_line((x0 + dx, yy), (x1 + dx, yy), dxfattribs={"layer": L_STAIR})
            yy += 275
        draw_text(msp, "LÊN", ((x0 + x1) / 2 + dx, (y0 + y1) / 2), 220, L_STAIR)

    for rs in risers:
        x, y = rs["position_mm"]
        w_, d_ = rs["size_mm"]
        pts = [(x + dx, y), (x + w_ + dx, y), (x + w_ + dx, y + d_), (x + dx, y + d_)]
        msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": L_SHAFT})
        draw_text(msp, rs["id"], (x + w_ / 2 + dx, y + d_ / 2), 200, L_SHAFT)

    for rk in fl["rack_candidates"]:
        x, y = rk["position_mm"]
        pts = [(x - 300 + dx, y - 300), (x + 300 + dx, y - 300),
               (x + 300 + dx, y + 300), (x - 300 + dx, y + 300)]
        msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": L_DEVICE})
        draw_text(msp, "RACK", (x + dx, y + 500), 200, L_DEVICE)

    for dm in fl["dimensions"]:
        draw_dim(msp, dm, dim_offsets[dm["id"]], dx)

    title = f"{fl['name'].upper()} - cao độ {int(fl['elevation_mm'])} mm"
    draw_text(msp, title, (dx + 0, title_y), 400)


def write_dxf(plan, dim_offsets, path):
    doc = ezdxf.new("R2013", setup=True)
    doc.units = ez_units.MM  # $INSUNITS = 4
    for name, color in LAYER_COLORS.items():
        doc.layers.add(name, color=color)
    doc.styles.add(TEXT_STYLE, font="arial.ttf")
    msp = doc.modelspace()
    all_pts = [p for fl in plan["floors"] for r in fl["rooms"] for p in r["polygon"]]
    title_y = min(p[1] for p in all_pts) - 2400
    for i, (fl, offs) in enumerate(zip(plan["floors"], dim_offsets)):
        # Trục đứng khai báo một lần nhưng vẽ ở mọi tầng nó xuyên qua.
        risers = [rs for f in plan["floors"] for rs in f["risers"]
                  if fl["id"] in rs["through_floor_ids"]]
        draw_floor(msp, fl, offs, i * FLOOR_GAP_MM, title_y, risers)
    doc.saveas(str(path))


def write_json(plan, path):
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(plan, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


# ---------------------------------------------------------------- chạy
def main():
    rules = load_json(RULES_FILE)
    samples = [
        ("nha-o-1-tang", build_house),
        ("showroom-2-tang", build_showroom),
    ]
    ok = True
    for stem, builder in samples:
        plan, dim_offsets = builder()
        errors = check_plan(plan, rules)
        json_path = HERE / f"{stem}.plan.json"
        dxf_path = HERE / f"{stem}.dxf"
        write_json(plan, json_path)
        write_dxf(plan, dim_offsets, dxf_path)
        dxf_errors, counts = check_dxf(dxf_path, plan)
        errors += dxf_errors

        total_m2 = sum(r["area_m2"] for fl in plan["floors"] for r in fl["rooms"]
                       if r["type"] not in OUTDOOR_TYPES)
        print(f"== {stem}")
        print(f"   JSON: {json_path}")
        print(f"   DXF : {dxf_path}")
        print(f"   tầng={len(plan['floors'])} phòng={sum(len(f['rooms']) for f in plan['floors'])} "
              f"tổng diện tích trong nhà={total_m2:.1f} m²")
        for label, n in counts.items():
            print(f"   {label}: {n}")
        if errors:
            ok = False
            for e in errors:
                print(f"   LỖI: {e}")
        else:
            print("   Kiểm tra schema, tham chiếu chéo, DXF ($INSUNITS=4): ĐẠT")
    if not ok:
        sys.exit(1)


if __name__ == "__main__":
    main()
