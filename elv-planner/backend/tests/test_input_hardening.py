"""Gia cố đầu vào: độ sâu JSON cho mọi body, RecursionError khi đọc JSON của model, giới hạn số liệu,
ký tự điều khiển/bidi trong tên, kẹp độ tin cậy AI, phòng ngoài trời do AI gán không được né kiểm tra tường,
giới hạn số cảnh báo, maxItems của schema, chữ ký DXF, ngân sách công việc DXF."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.analysis import dxf_reader, vision
from app.analysis.room_types import clean_label
from app.analysis.vision import Extraction, VisionError, parse_model_json, plan_from_extraction, sanitize_extraction
from app.services.plan_check import check_plan
from app.validation import validate_plan
from tests.helpers import csrf, load_sample_plan, login_as

TMP = Path(__file__).resolve().parent / ".tmp_input"


# ---------------------------------------------------------------- độ sâu JSON cho mọi body
def test_body_text_plain_qua_50_cap_bi_tu_choi(client):
    login_as(client, "sau_text")
    response = client.post(
        "/api/auth/login",
        content=b"[" * 51 + b"]" * 51,
        headers={"Content-Type": "text/plain"},
    )
    assert response.status_code == 422
    assert "lồng nhau" in response.json()["detail"]


def test_body_khong_content_type_qua_50_cap_bi_tu_choi(client):
    response = client.post("/api/auth/login", content=b"[" * 51 + b"]" * 51)
    assert response.status_code == 422


# ---------------------------------------------------------------- RecursionError khi đọc JSON model
def test_json_model_long_nhau_sau_bi_bat_thanh_loi_tieng_viet():
    text = '{"a": ' + "[" * 100000 + "]" * 100000 + "}"
    with pytest.raises(VisionError) as info:
        parse_model_json(text)
    assert "không đọc được" in str(info.value)


# ---------------------------------------------------------------- giới hạn số liệu
def test_so_do_qua_lon_bi_loai():
    data = {"dimensions": [{"value_mm": 1e7, "p1_px": [0, 0], "p2_px": [100, 0], "confidence": 0.9}]}
    ex = sanitize_extraction(data, _tile(), 2000, 2000)
    assert ex.dimensions == []
    assert ex.rejected == 1


def test_ti_le_ngoai_mien_hop_ly_bi_bo_qua_va_dung_gia_dinh():
    # 4000 mm dài 1 px -> 4000 mm/px, ngoài [0,001; 1000]: không được dùng.
    ex = Extraction(dimensions=[{"value_mm": 4000, "p1": (0, 0), "p2": (1, 0), "confidence": 0.9}])
    result = plan_from_extraction(ex, 500, 500, None)
    assert result["scale"]["assumed"] is True
    assert 0.001 <= result["scale"]["mm_per_px"] <= 1000


# ---------------------------------------------------------------- ký tự điều khiển và bidi
def test_clean_label_bo_ky_tu_dieu_khien_va_bidi():
    assert clean_label("Ph‮òng\x00 ng​ủ\n") == "Phòng ngủ"
    assert clean_label("⁦Bếp⁩") == "Bếp"
    assert clean_label("   ") == ""


def test_ten_phong_ai_duoc_lam_sach():
    data = {"rooms": [{"name": "‮Phòng\x07 khách", "center_px": [5, 5], "area_m2": 9.0, "confidence": 0.9}]}
    ex = sanitize_extraction(data, _tile(), 2000, 2000)
    assert ex.rooms[0]["name"] == "Phòng khách"


def test_ten_phong_dxf_duoc_lam_sach(tmp_path):
    import ezdxf

    doc = ezdxf.new("R2013", setup=True)
    doc.units = 4
    msp = doc.modelspace()
    _walled(msp, 0, 0, 4000, 4000)
    msp.add_text("‮Phòng\x01 ngủ", dxfattribs={"height": 200}).set_placement((2000, 2000))
    TMP.mkdir(exist_ok=True)
    path = TMP / "ten-bidi.dxf"
    doc.saveas(str(path))
    room = dxf_reader.analyze_dxf(path)["plan"]["floors"][0]["rooms"][0]
    assert room["name"] == "Phòng ngủ"


# ---------------------------------------------------------------- kẹp độ tin cậy AI
def test_do_tin_cay_ai_bi_kep_va_moi_phong_can_xac_nhan():
    ex = Extraction(
        rooms=[{"name": "Kho", "area_m2": 9.0, "polygon": [(0, 0), (3000, 0), (3000, 3000), (0, 3000)],
                "center": None, "confidence": 1.0}],
        dimensions=[{"value_mm": 3000, "p1": (0, 0), "p2": (300, 0), "confidence": 1.0}],
    )
    result = plan_from_extraction(ex, 4000, 4000, 10.0)
    room = result["plan"]["floors"][0]["rooms"][0]
    assert room["confidence"] <= 0.9
    assert room["needs_confirmation"] is True
    assert result["plan"]["floors"][0]["dimensions"][0]["confidence"] <= 0.9


# ---------------------------------------------------------------- phòng ngoài trời do AI gán
def test_phong_ai_ten_ngoai_troi_van_bi_kiem_tra_khep_tuong():
    ex = Extraction(rooms=[{"name": "Sân ngoài trời", "area_m2": 16.0,
                            "polygon": [(0, 0), (4000, 0), (4000, 4000), (0, 4000)],
                            "center": None, "confidence": 0.95}])
    result = plan_from_extraction(ex, 5000, 5000, 1.0)
    room = result["plan"]["floors"][0]["rooms"][0]
    assert room["type"] != "ngoai_troi" and room["type"] != "cong_san"
    assert room["needs_confirmation"] is True
    body = check_plan(result["plan"])
    assert "tuong_chua_khep" in {w["code"] for w in body["warnings"]}


# ---------------------------------------------------------------- giới hạn số cảnh báo
def test_check_plan_gioi_han_so_canh_bao():
    plan = load_sample_plan()
    floor = plan["floors"][0]
    base = floor["rooms"][0]
    rooms = []
    for index in range(300):
        room = dict(base)
        room["id"] = f"RX-{index}"
        room["polygon"] = [[0, 0], [4000, 0], [4000, 4000], [0, 4000]]
        room["area_m2"] = 16.0
        rooms.append(room)
    floor["rooms"] = rooms
    floor["walls"] = []
    floor["openings"] = []
    floor["dimensions"] = []
    floor["stairs"] = []
    floor["risers"] = []
    floor["rack_candidates"] = []
    body = check_plan(plan)
    assert len(body["warnings"]) <= 201
    assert "con_canh_bao" in {w["code"] for w in body["warnings"]}


# ---------------------------------------------------------------- maxItems của schema
def test_schema_tu_choi_qua_5000_tuong():
    plan = load_sample_plan()
    wall = plan["floors"][0]["walls"][0]
    plan["floors"][0]["walls"] = [dict(wall, id=f"W{i}") for i in range(5001)]
    body = check_plan(plan)
    assert body["valid"] is False
    assert body["errors"][0]["code"] == "schema"


def test_schema_tu_choi_ten_phong_qua_200_ky_tu():
    plan = load_sample_plan()
    plan["floors"][0]["rooms"][0]["name"] = "a" * 201
    with pytest.raises(Exception):
        validate_plan(plan)


def test_schema_tu_choi_da_giac_qua_500_dinh():
    plan = load_sample_plan()
    plan["floors"][0]["rooms"][0]["polygon"] = [[i, i] for i in range(501)]
    with pytest.raises(Exception):
        validate_plan(plan)


def test_maxitems_cua_schema_khop_hang_so_gioi_han():
    """Giới hạn trong plan.schema.json phải đúng bằng hằng số trong app/analysis/limits.py."""
    import json

    from app.analysis import limits

    schema = json.loads((Path(__file__).resolve().parents[1] / "app" / "schemas" / "plan.schema.json")
                        .read_text(encoding="utf-8"))
    floor = schema["$defs"]["floor"]["properties"]
    assert floor["walls"]["maxItems"] == limits.MAX_WALLS
    assert floor["rooms"]["maxItems"] == limits.MAX_ROOMS
    assert floor["openings"]["maxItems"] == limits.MAX_OPENINGS
    assert floor["dimensions"]["maxItems"] == limits.MAX_DIMENSIONS
    assert floor["stairs"]["maxItems"] == limits.MAX_STAIRS
    assert schema["$defs"]["polygon"]["maxItems"] == limits.MAX_POLYGON_POINTS
    assert schema["$defs"]["room"]["properties"]["name"]["maxLength"] == limits.MAX_NAME_LENGTH
    assert schema["properties"]["floors"]["maxItems"] == limits.MAX_FLOORS


# ---------------------------------------------------------------- chữ ký DXF
def test_dxf_khong_co_chu_ky_khong_di_qua_che_do_phuc_hoi(tmp_path):
    path = tmp_path / "gia.dxf"
    path.write_bytes(b"0\nSECTION\n2\nENTITIES\n0\nLINE\n10\nabc\n")
    with pytest.raises(dxf_reader.DxfError) as info:
        dxf_reader.analyze_dxf(path)
    assert "DXF" in str(info.value)


# ---------------------------------------------------------------- ngân sách công việc DXF
def test_vuot_ngan_sach_dinh_bi_dung_som(monkeypatch):
    import ezdxf

    doc = ezdxf.new("R2013", setup=True)
    doc.units = 4
    _walled(doc.modelspace(), 0, 0, 4000, 4000)
    TMP.mkdir(exist_ok=True)
    path = TMP / "ngan-sach.dxf"
    doc.saveas(str(path))
    monkeypatch.setattr(dxf_reader, "MAX_PRIMITIVES", 3)
    with pytest.raises(dxf_reader.DxfError) as info:
        dxf_reader.analyze_dxf(path)
    assert "quá phức tạp" in str(info.value)


def test_vuot_ngan_sach_thoi_gian_bi_dung(monkeypatch):
    import ezdxf

    doc = ezdxf.new("R2013", setup=True)
    doc.units = 4
    _walled(doc.modelspace(), 0, 0, 4000, 4000)
    TMP.mkdir(exist_ok=True)
    path = TMP / "thoi-gian.dxf"
    doc.saveas(str(path))
    monkeypatch.setattr(dxf_reader, "WORK_SECONDS", -1.0)
    with pytest.raises(dxf_reader.DxfError) as info:
        dxf_reader.analyze_dxf(path)
    assert "quá lâu" in str(info.value)


# ---------------------------------------------------------------- hỗ trợ
def _tile():
    return vision.Tile(data_b64="", box=(0, 0, 1000, 1000), scale=1.0)


def _walled(msp, x0, y0, x1, y1, thickness=100):
    h = thickness / 2
    for xa, ya, xb, yb in [
        (x0 - h, y0 - h, x1 + h, y0 + h), (x1 - h, y0 - h, x1 + h, y1 + h),
        (x0 - h, y1 - h, x1 + h, y1 + h), (x0 - h, y0 - h, x0 + h, y1 + h),
    ]:
        msp.add_lwpolyline([(xa, ya), (xb, ya), (xb, yb), (xa, yb)], close=True, dxfattribs={"layer": "TUONG"})
