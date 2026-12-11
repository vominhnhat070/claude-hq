"""Xuất DXF (ezdxf, R2010, đơn vị mm, INSUNITS=4).

Layer:
  mặt bằng  MB-TUONG (tường), MB-CUA (cửa đi, cửa sổ), MB-TEN-PHONG (tên và diện tích phòng),
            MB-KICH-THUOC (kích thước), MB-CAU-THANG, MB-KHUNG (khung tên, chú giải, tên tầng, hướng Bắc)
  thiết bị  ELV-CAMERA (camera, đỏ), ELV-WIFI (AP, xanh), ELV-RACK (tủ rack, tím)
  đường cáp ELV-CAP CAMERA (đỏ), ELV-CAP WIFI (xanh) - polyline, nhãn tên và chiều dài

Bản vẽ không có vùng nhìn camera và vùng phủ wifi (theo yêu cầu người dùng). Ký hiệu camera và AP đọc từ
symbols.json (lấy từ block CameraDome và AccessPoint trong bản vẽ của người dùng, đơn vị mm).

Tên layer có dấu cách theo yêu cầu gốc (layer_style="space"). layer_style="underscore" đổi dấu cách thành gạch dưới,
dùng khi phần mềm CAD đích cắt khoảng trắng trong tên layer. Nhiều tầng: dịch ngang (export.model.floor_offsets).
Nội dung bản vẽ không được ghi vào log.
"""

from __future__ import annotations

import io
import json
import math
from collections.abc import Mapping
from datetime import date
from pathlib import Path

import ezdxf

from app.design import geometry as g
from app.export.model import ExportModel, floor_offsets
from app.export.plan_geom import (
    DOOR_WIDTH_FALLBACK, clean, fmt_m, openings_gaps, shift, split_by_floor, wall_rect, wall_segments,
)

LAYER_SPEC = {
    # khóa: (tên mặc định, màu ACI)
    "wall": ("MB-TUONG", 8),
    "door": ("MB-CUA", 3),
    "room": ("MB-TEN-PHONG", 7),
    "dim": ("MB-KICH-THUOC", 2),
    "stair": ("MB-CAU-THANG", 4),
    "frame": ("MB-KHUNG", 7),
    "camera": ("ELV-CAMERA", 1),
    "wifi": ("ELV-WIFI", 5),
    "rack": ("ELV-RACK", 6),
    "cap_camera": ("ELV-CAP CAMERA", 1),
    "cap_wifi": ("ELV-CAP WIFI", 5),
}
TEXT_STYLE = "ELV_VN"
TEXT_FONT = "arial.ttf"
SYMBOLS = json.loads(Path(__file__).with_name("symbols.json").read_text(encoding="utf-8"))
CODE_COLOR = 5  # mã thiết bị trong thân camera: chữ xanh như ký hiệu gốc
CAM_KINDS = ("camera_dome", "camera_body")
DIM_OFFSET_MM = 450.0
FRAME_W_MM = 14000.0
FRAME_H_MM = 3200.0

BLOCK_OF = {"camera_dome": "ELV_DOME", "camera_body": "ELV_BODY", "ap": "ELV_AP", "rack": "ELV_RACK"}
LAYER_OF = {"camera_dome": "camera", "camera_body": "camera", "ap": "wifi", "rack": "rack"}


def layer_names(style: str) -> dict[str, str]:
    """Tên layer theo kiểu. 'space' giữ dấu cách, 'underscore' thay bằng gạch dưới."""
    if style not in ("space", "underscore"):
        raise ValueError("layer_style chỉ nhận 'space' hoặc 'underscore'.")
    out = {}
    for key, (name, _) in LAYER_SPEC.items():
        out[key] = name.replace(" ", "_") if style == "underscore" else name
    return out






def run_segments(model: ExportModel, kind: str) -> list[list[tuple[str, list[tuple[float, float]]]]]:
    """Các đoạn polyline (tách theo tầng) của tuyến loại 'camera' hoặc 'ap'. Dùng để vẽ và để kiểm thử đếm."""
    wanted = CAM_KINDS if kind == "camera" else ("ap",)
    out = []
    for run in model.reachable_runs:
        if run["device_type"] in wanted:
            out.extend(split_by_floor(run))
    return out












def _draw_walls_and_openings(msp, floor: Mapping, off, names: dict[str, str]) -> None:
    gaps = openings_gaps(floor)
    walls = {w["id"]: w for w in floor.get("walls", [])}
    for wall in floor.get("walls", []):
        for a, b in wall_segments(wall, gaps.get(wall["id"], [])):
            corners = [shift(p, off) for p in wall_rect(a, b, float(wall["thickness_mm"]))]
            msp.add_lwpolyline(corners, close=True, dxfattribs={"layer": names["wall"]})
    for op in floor.get("openings", []) or []:
        wall = walls.get(op["wall_id"])
        if wall is None:
            continue
        p1, p2 = wall["p1"], wall["p2"]
        length = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
        if length <= 0:
            continue
        ux, uy = (p2[0] - p1[0]) / length, (p2[1] - p1[1]) / length
        nx, ny = -uy, ux
        w = float(op.get("width_mm", DOOR_WIDTH_FALLBACK))
        cx, cy = op["center_mm"]
        t = float(wall["thickness_mm"])
        start = (cx - ux * w / 2.0, cy - uy * w / 2.0)
        if op["kind"] == "cua_di":
            hinge = shift(start, off)
            leaf_end = (hinge[0] + nx * w, hinge[1] + ny * w)
            msp.add_line(hinge, leaf_end, dxfattribs={"layer": names["door"]})
            a0 = math.degrees(math.atan2(uy, ux))
            a1 = math.degrees(math.atan2(ny, nx))
            msp.add_arc(hinge, radius=w, start_angle=a0, end_angle=a1, dxfattribs={"layer": names["door"]})
        else:  # cửa sổ: ba nét song song trong lỗ mở
            for k in (-t / 2.0, 0.0, t / 2.0):
                p = (start[0] + nx * k, start[1] + ny * k)
                q = (p[0] + ux * w, p[1] + uy * w)
                msp.add_line(shift(p, off), shift(q, off), dxfattribs={"layer": names["door"]})


def _draw_dims(msp, floor: Mapping, off, names: dict[str, str]) -> None:
    for dim in floor.get("dimensions", []) or []:
        p1, p2 = dim["p1"], dim["p2"]
        length = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
        if length <= 0:
            continue
        nx, ny = -(p2[1] - p1[1]) / length, (p2[0] - p1[0]) / length
        o = DIM_OFFSET_MM
        a = (p1[0] + nx * o, p1[1] + ny * o)
        b = (p2[0] + nx * o, p2[1] + ny * o)
        msp.add_line(shift(a, off), shift(b, off), dxfattribs={"layer": names["dim"]})
        msp.add_line(shift(p1, off), shift((p1[0] + nx * (o + 120), p1[1] + ny * (o + 120)), off),
                     dxfattribs={"layer": names["dim"]})
        msp.add_line(shift(p2, off), shift((p2[0] + nx * (o + 120), p2[1] + ny * (o + 120)), off),
                     dxfattribs={"layer": names["dim"]})
        mid = ((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0)
        msp.add_text(f"{float(dim['value_mm']):.0f}", dxfattribs={
            "layer": names["dim"], "height": 180, "style": TEXT_STYLE,
        }).set_placement(shift(mid, off), align=ezdxf.enums.TextEntityAlignment.MIDDLE_CENTER)


def _room_text(room: Mapping) -> str:
    area = float(room.get("area_m2", 0.0))
    return f"{clean(room['name'])}\\P{area:.1f}".replace(".", ",") + " m²"


def _add_symbol(block, symbol: Mapping) -> None:
    for item in symbol["entities"]:
        kind = item["type"]
        if kind == "line":
            block.add_line(item["p1"], item["p2"])
        elif kind == "arc":
            block.add_arc(item["center"], item["radius"], item["start"], item["end"])
        elif kind == "polyline":
            block.add_lwpolyline(item["points"], format="xyb", close=item["closed"])
        else:
            block.add_text(item["text"], dxfattribs={"height": item["height"], "style": TEXT_STYLE}).set_placement(
                item["insert"])


def _define_blocks(doc) -> None:
    """Ký hiệu thiết bị: nét trên layer 0 (màu theo layer chèn). Hướng nhìn camera là trục +x của block."""
    for kind, symbol in (("camera_dome", "camera"), ("camera_body", "camera"), ("ap", "ap")):
        _add_symbol(doc.blocks.new(BLOCK_OF[kind]), SYMBOLS[symbol])
    rack = doc.blocks.new(BLOCK_OF["rack"])
    rack.add_lwpolyline([(-300, -200), (300, -200), (300, 200), (-300, 200)], close=True)
    rack.add_line((-300, -200), (300, 200))
    rack.add_line((-300, 200), (300, -200))


def _draw_camera_code(msp, code: str, base, rotation: float, layer: str) -> None:
    """Mã thiết bị nằm trong thân camera, xoay theo camera và không bao giờ bị lộn ngược."""
    label = SYMBOLS["camera"]["code_label"]
    angle = math.radians(rotation)
    cx, cy = label["center"]
    centre = (base[0] + cx * math.cos(angle) - cy * math.sin(angle),
              base[1] + cx * math.sin(angle) + cy * math.cos(angle))
    text_rot = (rotation + label["rotation"]) % 360.0
    if 90.0 < text_rot <= 270.0:
        text_rot -= 180.0
    msp.add_text(code, dxfattribs={
        "layer": layer, "color": CODE_COLOR, "height": label["height"], "rotation": text_rot, "style": TEXT_STYLE,
    }).set_placement(centre, align=ezdxf.enums.TextEntityAlignment.MIDDLE_CENTER)


def _draw_devices(msp, model: ExportModel, offsets, names: dict[str, str]) -> None:
    for fl in model.floors:
        off = offsets[fl["id"]]
        for d in model.devices:
            if d["floor_id"] != fl["id"]:
                continue
            base = shift((d["x"], d["y"]), off)
            # Ký hiệu AP có chữ WIFI nên giữ thẳng đứng; thiết bị khác xoay theo hướng.
            # 0 = +y theo chiều kim đồng hồ -> góc CCW từ +x
            rot = 0.0 if d["type"] == "ap" else 90.0 - float(d.get("direction_deg", 0.0))
            layer = names[LAYER_OF[d["type"]]]
            msp.add_blockref(BLOCK_OF[d["type"]], base, dxfattribs={"layer": layer, "rotation": rot})
            code = clean(d.get("code", d["id"]))
            if d["type"] == "rack":
                label = f"{code} - {fl['name']}"
                msp.add_text(label, dxfattribs={"layer": layer, "height": 220, "style": TEXT_STYLE}).set_placement(
                    (base[0] + 380, base[1] + 260))
                continue
            if d["type"] in CAM_KINDS:
                _draw_camera_code(msp, code, base, rot, layer)
                continue
            msp.add_text(code, dxfattribs={"layer": layer, "height": 160, "style": TEXT_STYLE}).set_placement(
                (base[0] + 360, base[1] + 280))


def _draw_runs(msp, model: ExportModel, offsets, names: dict[str, str]) -> None:
    for run in model.reachable_runs:
        layer = names["cap_camera"] if run["device_type"] in CAM_KINDS else names["cap_wifi"]
        segs = split_by_floor(run)
        if not segs:
            continue
        label = f"{run.get('device_code', run['id'])}: {fmt_m(run['total_m'])} m"
        placed = False
        for seg in segs:
            floor_id, pts = seg[0][0], seg[0][1]
            shifted = [shift(p, offsets[floor_id]) for p in pts]
            msp.add_lwpolyline(shifted, dxfattribs={"layer": layer, "lineweight": 35})
            if not placed:
                mid = shifted[len(shifted) // 2]
                msp.add_text(label, dxfattribs={"layer": layer, "height": 150, "style": TEXT_STYLE}).set_placement(
                    (mid[0] + 120, mid[1] + 120))
                placed = True


def _draw_frame(msp, model: ExportModel, bounds, names: dict[str, str], issued: date) -> None:
    minx, miny, _, _ = bounds
    fx, fy = minx, miny - FRAME_H_MM - 1500.0
    corners = [(fx, fy), (fx + FRAME_W_MM, fy), (fx + FRAME_W_MM, fy + FRAME_H_MM), (fx, fy + FRAME_H_MM)]
    msp.add_lwpolyline(corners, close=True, dxfattribs={"layer": names["frame"]})
    rows = [
        f"DỰ ÁN: {clean(model.project_name)}",
        f"ĐỊA CHỈ: {clean(model.address or '(chưa có)')}",
        f"NGƯỜI LẬP: {clean(model.author)}",
        f"NGÀY: {issued:%d/%m/%Y}",
        "ĐƠN VỊ BẢN VẼ: mm (INSUNITS = 4). TỈ LỆ IN: xem bản PDF.",
    ]
    for index, text in enumerate(rows):
        msp.add_text(text, dxfattribs={"layer": names["frame"], "height": 260, "style": TEXT_STYLE}).set_placement(
            (fx + 200, fy + FRAME_H_MM - 420 - index * 480))
    legend_x = fx + FRAME_W_MM + 800
    legend = [
        ("camera", "Camera dome / thân (đỏ)"),
        ("wifi", "AP wifi (xanh)"),
        ("rack", "Tủ rack (tím)"),
        ("cap_camera", "Tuyến cáp camera (đỏ)"),
        ("cap_wifi", "Tuyến cáp wifi (xanh)"),
    ]
    for index, (key, text) in enumerate(legend):
        y = fy + FRAME_H_MM - 300 - index * 480
        msp.add_circle((legend_x, y + 80), 120, dxfattribs={"layer": names["frame"]})
        msp.add_text(text, dxfattribs={"layer": names["frame"], "height": 240, "style": TEXT_STYLE}).set_placement(
            (legend_x + 350, y))
    # Hướng Bắc: mũi tên tại góc trái trên của bản vẽ tầng đầu.
    north = math.radians(float(model.plan["project"].get("north_deg", 0.0)))
    cx, cy = minx - 1500.0, miny + 500.0
    tip = (cx + math.sin(north) * 1200, cy + math.cos(north) * 1200)
    msp.add_line((cx, cy), tip, dxfattribs={"layer": names["frame"]})
    msp.add_text("B", dxfattribs={"layer": names["frame"], "height": 260, "style": TEXT_STYLE}).set_placement(
        (tip[0] + 100, tip[1] + 100))


def build_dxf(model: ExportModel, layer_style: str = "space") -> bytes:
    """Sinh DXF R2010 (bytes UTF-8). Không ghi file ở đây."""
    names = layer_names(layer_style)
    doc = ezdxf.new("R2010", setup=True)  # nạp kiểu nét chuẩn (DASHED, ...)
    doc.header["$INSUNITS"] = 4
    doc.header["$MEASUREMENT"] = 1
    doc.styles.add(TEXT_STYLE, font=TEXT_FONT)
    for key, (default, color) in LAYER_SPEC.items():
        doc.layers.add(names[key], color=color)
    _define_blocks(doc)
    msp = doc.modelspace()
    offsets = floor_offsets(model.plan)

    all_pts = []
    for fl in model.floors:
        off = offsets[fl["id"]]
        _draw_walls_and_openings(msp, fl, off, names)
        _draw_dims(msp, fl, off, names)
        for stair in fl.get("stairs", []) or []:
            pts = [shift(p, off) for p in stair["polygon"]]
            msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": names["stair"]})
        floor_pts = []
        for room in fl.get("rooms", []):
            cx, cy = g.centroid(room["polygon"])
            msp.add_mtext(_room_text(room), dxfattribs={"layer": names["room"], "char_height": 230,
                                                        "style": TEXT_STYLE}).set_location(shift((cx, cy), off))
            floor_pts += [shift(p, off) for p in room["polygon"]]
        for w in fl.get("walls", []):
            floor_pts += [shift(w["p1"], off), shift(w["p2"], off)]
        all_pts += floor_pts
        top = max((p[1] for p in floor_pts), default=off[1])
        msp.add_text(fl["name"].upper(), dxfattribs={"layer": names["frame"], "height": 420,
                                                     "style": TEXT_STYLE}).set_placement((off[0], top + 800))
    _draw_devices(msp, model, offsets, names)
    _draw_runs(msp, model, offsets, names)
    xs = [p[0] for p in all_pts] or [0.0]
    ys = [p[1] for p in all_pts] or [0.0]
    bounds = (min(xs), min(ys), max(xs), max(ys))
    _draw_frame(msp, model, bounds, names, model.issued_on)
    buf = io.StringIO()
    doc.write(buf)
    return buf.getvalue().encode("utf-8")
