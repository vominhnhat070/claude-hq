"""Quy ước diện tích: phòng đo tới LÒNG THÔNG THỦY (mép trong tường), không tới tâm tường.

Mẫu trong samples/*.plan.json được dựng theo tọa độ tâm tường, nên diện tích thông thủy của mẫu được
suy ra từ hình học mẫu (co mỗi cạnh phòng vào nửa độ dày tường nằm ở cạnh đó) rồi so với DXF.
"""

from __future__ import annotations

import json
from pathlib import Path

import ezdxf
import pytest
from ezdxf import units as ez_units

from app.analysis.dxf_reader import analyze_dxf

from .helpers import ROOT

SAMPLES = ROOT / "samples"
TMP_DIR = Path(__file__).resolve().parent / ".tmp_dxf"
OUTDOOR = {"cong_san", "ngoai_troi"}


# ---------------------------------------------------------------- hình học mẫu
def expected_clear_area(room: dict, walls: list[dict]) -> float:
    """Diện tích thông thủy (m²) của một phòng hình chữ nhật trong mẫu tâm tường.

    Mỗi cạnh của phòng nằm trên tâm một bức tường song song có đoạn chồng lên cạnh đó: co cạnh vào
    nửa độ dày tường. Cạnh không có tường (sân, ngoài trời) giữ nguyên.
    """
    xs = [p[0] for p in room["polygon"]]
    ys = [p[1] for p in room["polygon"]]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)

    def half_thickness(horizontal: bool, coord: float, lo: float, hi: float) -> float:
        best = 0.0
        for w in walls:
            (ax, ay), (bx, by) = w["p1"], w["p2"]
            if horizontal and abs(ay - by) <= 1 and abs(ay - coord) <= 1:
                overlap = min(max(ax, bx), hi) - max(min(ax, bx), lo)
            elif not horizontal and abs(ax - bx) <= 1 and abs(ax - coord) <= 1:
                overlap = min(max(ay, by), hi) - max(min(ay, by), lo)
            else:
                continue
            if overlap > 0:
                best = max(best, w["thickness_mm"] / 2)
        return best

    left = half_thickness(False, x0, y0, y1)
    right = half_thickness(False, x1, y0, y1)
    bottom = half_thickness(True, y0, x0, x1)
    top = half_thickness(True, y1, x0, x1)
    width = (x1 - x0) - left - right
    height = (y1 - y0) - bottom - top
    return width * height / 1e6


@pytest.mark.parametrize("sample", ["nha-o-1-tang", "showroom-2-tang"])
def test_dien_tich_doc_mau_bang_dien_tich_thong_thuy(sample):
    data = json.loads((SAMPLES / f"{sample}.plan.json").read_text(encoding="utf-8"))
    plan = analyze_dxf(SAMPLES / f"{sample}.dxf")["plan"]
    for floor_index, floor in enumerate(data["floors"]):
        got = {r["name"]: r["area_m2"] for r in plan["floors"][floor_index]["rooms"]}
        for room in floor["rooms"]:
            if room["type"] in OUTDOOR:
                continue
            want = expected_clear_area(room, floor["walls"])
            assert got[room["name"]] == pytest.approx(want, rel=0.01, abs=0.02), room["name"]


def test_mau_nha_o_tam_tuong_va_thong_thuy_khac_nhau_ro_rang():
    """Chứng minh quy ước có ý nghĩa: phòng ngủ 4 x 4 m tâm tường có diện tích thông thủy nhỏ hơn."""
    data = json.loads((SAMPLES / "nha-o-1-tang.plan.json").read_text(encoding="utf-8"))
    room = next(r for r in data["floors"][0]["rooms"] if r["id"] == "R-PN1")
    centerline = room["area_m2"]
    clear = expected_clear_area(room, data["floors"][0]["walls"])
    assert centerline == pytest.approx(16.0)
    assert clear < centerline - 0.5


# ---------------------------------------------------------------- hình hộp tổng hợp
def test_hop_kin_tuong_day_100_cho_dien_tich_thong_thuy():
    doc = _new_doc()
    _walled_box(doc.modelspace(), 0, 0, 4000, 4000, thickness=100)
    doc.modelspace().add_text("Phòng ngủ 1", dxfattribs={"height": 200}).set_placement((2000, 2000))
    room = analyze_dxf(_save(doc, "thong-thuy-100.dxf"))["plan"]["floors"][0]["rooms"][0]
    assert room["area_m2"] == pytest.approx(3.9 * 3.9, rel=0.005)
    xs = [p[0] for p in room["polygon"]]
    ys = [p[1] for p in room["polygon"]]
    assert min(xs) == pytest.approx(50, abs=2) and max(xs) == pytest.approx(3950, abs=2)
    assert min(ys) == pytest.approx(50, abs=2) and max(ys) == pytest.approx(3950, abs=2)


def test_hop_chu_nhat_tuong_day_200_khong_vuong():
    doc = _new_doc()
    _walled_box(doc.modelspace(), 0, 0, 5000, 3000, thickness=200)
    doc.modelspace().add_text("Kho", dxfattribs={"height": 200}).set_placement((2500, 1500))
    room = analyze_dxf(_save(doc, "thong-thuy-200.dxf"))["plan"]["floors"][0]["rooms"][0]
    assert room["area_m2"] == pytest.approx(4.8 * 2.8, rel=0.005)


def test_phong_khong_co_tuong_quanh_khong_bi_co_vao():
    """Cạnh không có tường đỡ (phòng hở) không được co, nhưng vẫn bị cảnh báo khi dựng hình chữ nhật."""
    doc = _new_doc()
    doc.modelspace().add_line((0, 0), (4000, 0), dxfattribs={"layer": "TUONG"})
    doc.modelspace().add_text("Phòng ngủ 1", dxfattribs={"height": 200}).set_placement((2000, 2000))
    result = analyze_dxf(_save(doc, "ho-thong-thuy.dxf"))
    assert "room_fallback" in {w["code"] for w in result["warnings"]}


# ---------------------------------------------------------------- hỗ trợ
def _new_doc(units: int = ez_units.MM):
    doc = ezdxf.new("R2013", setup=True)
    doc.units = units
    return doc


def _walled_box(msp, x0, y0, x1, y1, thickness, layer="TUONG"):
    """Bốn tường dày (mỗi tường một polyline hình chữ nhật) bao quanh hình chữ nhật tâm tường."""
    h = thickness / 2
    rects = [
        (x0 - h, y0 - h, x1 + h, y0 + h),
        (x1 - h, y0 - h, x1 + h, y1 + h),
        (x0 - h, y1 - h, x1 + h, y1 + h),
        (x0 - h, y0 - h, x0 + h, y1 + h),
    ]
    for xa, ya, xb, yb in rects:
        msp.add_lwpolyline([(xa, ya), (xb, ya), (xb, yb), (xa, yb)], close=True, dxfattribs={"layer": layer})


def _save(doc, name: str) -> Path:
    TMP_DIR.mkdir(exist_ok=True)
    path = TMP_DIR / name
    doc.saveas(str(path))
    return path
