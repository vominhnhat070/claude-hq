"""Kiểm thử đọc DXF: hai bản vẽ mẫu phải khớp *.plan.json, đơn vị INSUNITS, tường, cửa, phòng, lỗi."""

from __future__ import annotations

import json
from pathlib import Path

import ezdxf
import pytest
from ezdxf import units as ez_units

from app.analysis.dxf_reader import DxfError, analyze_dxf
from app.validation import validate_plan

from .helpers import ROOT
from .test_dxf_thong_thuy import expected_clear_area

SAMPLES = ROOT / "samples"
TMP_DIR = Path(__file__).resolve().parent / ".tmp_dxf"


def _expected(sample: str) -> list[dict]:
    data = json.loads((SAMPLES / f"{sample}.plan.json").read_text(encoding="utf-8"))
    return data["floors"]


@pytest.mark.parametrize("sample", ["nha-o-1-tang", "showroom-2-tang"])
def test_doc_mau_khop_plan_json(sample):
    """Số phòng và tên khớp file *.plan.json. Diện tích là THÔNG THỦY: so với diện tích suy ra từ
    hình học mẫu (mẫu lưu tọa độ tâm tường, xem test_dxf_thong_thuy.py)."""
    plan = analyze_dxf(SAMPLES / f"{sample}.dxf")["plan"]
    validate_plan(plan)

    expected_floors = _expected(sample)
    assert len(plan["floors"]) == len(expected_floors)
    for index, expected_floor in enumerate(expected_floors):
        got_rooms = {r["name"]: r for r in plan["floors"][index]["rooms"]}
        expected_rooms = {
            r["name"]: expected_clear_area(r, expected_floor["walls"])
            for r in expected_floor["rooms"] if r["type"] not in ("cong_san", "ngoai_troi")
        }
        names = {r["name"] for r in expected_floor["rooms"]}
        assert set(got_rooms) == names, sorted(got_rooms)
        for name, area in expected_rooms.items():
            assert got_rooms[name]["area_m2"] == pytest.approx(area, rel=0.01, abs=0.02), name


def test_doc_mau_insunits_mm_khong_can_xac_nhan():
    result = analyze_dxf(SAMPLES / "nha-o-1-tang.dxf")
    assert result["scale"]["mm_per_px"] == pytest.approx(1.0)
    assert result["scale"]["assumed"] is False
    assert "units_guessed" not in {w["code"] for w in result["warnings"]}
    assert all(not r["needs_confirmation"] for r in result["plan"]["floors"][0]["rooms"])


def test_tang_cao_do_tu_tieu_de():
    floors = analyze_dxf(SAMPLES / "showroom-2-tang.dxf")["plan"]["floors"]
    assert [f["name"] for f in floors] == ["Tầng 1", "Tầng 2"]
    assert [f["elevation_mm"] for f in floors] == [0, 3600]


def test_cua_di_va_cua_so_duoc_nhan_dien():
    floor = analyze_dxf(SAMPLES / "nha-o-1-tang.dxf")["plan"]["floors"][0]
    openings = floor["openings"]
    kinds = {o["kind"] for o in openings}
    assert {"cua_di", "cua_so"} <= kinds
    door = next(o for o in openings if o["kind"] == "cua_di")
    assert door["width_mm"] == pytest.approx(800, abs=5)
    wall_ids = {w["id"] for w in floor["walls"]}
    assert all(o["wall_id"] in wall_ids for o in openings)


def test_tuong_co_do_day_tu_cap_duong_song_song():
    """Hai nét LINE song song cách 200 mm tạo một tường có độ dày 200 mm, không dùng mặc định 100."""
    doc = _new_doc()
    msp = doc.modelspace()
    msp.add_line((0, 0), (4000, 0), dxfattribs={"layer": "TUONG"})
    msp.add_line((0, 200), (4000, 200), dxfattribs={"layer": "TUONG"})
    walls = analyze_dxf(_save(doc, "cap-song-song.dxf"))["plan"]["floors"][0]["walls"]
    assert [w["thickness_mm"] for w in walls] == [200]
    assert walls[0]["p1"][1] == pytest.approx(100) and walls[0]["p2"][1] == pytest.approx(100)


def test_tuong_don_dung_do_day_mac_dinh_co_gia_dinh():
    doc = _new_doc()
    doc.modelspace().add_line((0, 0), (4000, 0), dxfattribs={"layer": "TUONG"})
    walls = analyze_dxf(_save(doc, "net-don.dxf"))["plan"]["floors"][0]["walls"]
    assert walls[0]["thickness_mm"] == 100
    assert walls[0]["needs_confirmation"] is True
    assert "thickness_mm" in walls[0]["assumed_fields"]


def test_phong_khong_khep_kin_dung_hinh_chu_nhat_du_phong():
    doc = _new_doc()
    doc.modelspace().add_line((0, 0), (4000, 0), dxfattribs={"layer": "TUONG"})
    doc.modelspace().add_text("Phòng ngủ 1", dxfattribs={"height": 200}).set_placement((2000, 2000))
    result = analyze_dxf(_save(doc, "ho.dxf"))
    room = result["plan"]["floors"][0]["rooms"][0]
    assert room["name"] == "Phòng ngủ 1"
    assert room["type"] == "phong_ngu"
    assert room["needs_confirmation"] is True
    assert "room_fallback" in {w["code"] for w in result["warnings"]}


def test_insunits_0_doan_don_vi_theo_met():
    """Không ghi đơn vị, kích thước 4 x 4 (đơn vị thực là m): đoán mét, phòng khoảng 16 m²."""
    doc = _new_doc(units=0)
    msp = doc.modelspace()
    _walled_box(msp, 0, 0, 4.0, 4.0, thickness=0.1)
    msp.add_text("Phòng khách", dxfattribs={"height": 0.2}).set_placement((2.0, 2.0))
    result = analyze_dxf(_save(doc, "met.dxf"))
    assert result["scale"]["mm_per_px"] == pytest.approx(1000.0)
    assert result["scale"]["assumed"] is True
    assert "units_guessed" in {w["code"] for w in result["warnings"]}
    room = result["plan"]["floors"][0]["rooms"][0]
    assert room["area_m2"] == pytest.approx(3.9 * 3.9, rel=0.01)  # thông thủy: trừ nửa tường 0,1 m mỗi cạnh


def test_insunits_met_khai_bao_ro_rang():
    doc = _new_doc(units=6)
    msp = doc.modelspace()
    _walled_box(msp, 0, 0, 3.0, 5.0, thickness=0.1)
    msp.add_text("Kho", dxfattribs={"height": 0.2}).set_placement((1.5, 2.5))
    result = analyze_dxf(_save(doc, "met-khai-bao.dxf"))
    assert result["scale"]["mm_per_px"] == pytest.approx(1000.0)
    assert result["scale"]["assumed"] is False
    assert result["plan"]["floors"][0]["rooms"][0]["area_m2"] == pytest.approx(2.9 * 4.9, rel=0.01)


def test_dimension_doc_gia_tri_do():
    doc = _new_doc()
    msp = doc.modelspace()
    _walled_box(msp, 0, 0, 4000, 3000, thickness=100)
    msp.add_text("Kho", dxfattribs={"height": 200}).set_placement((2000, 1500))
    msp.add_linear_dim(base=(0, -800), p1=(0, 0), p2=(4000, 0)).render()
    dims = analyze_dxf(_save(doc, "kich-thuoc.dxf"))["plan"]["floors"][0]["dimensions"]
    assert any(d["value_mm"] == pytest.approx(4000, abs=1) for d in dims)


def test_file_dxf_hong_bao_loi_tieng_viet():
    TMP_DIR.mkdir(exist_ok=True)
    path = TMP_DIR / "hong.dxf"
    path.write_bytes(b"0\nSECTION\n2\nENTITIES\n0\nLINE\n10\nabc\n")
    with pytest.raises(DxfError) as info:
        analyze_dxf(path)
    assert "DXF" in str(info.value)


def test_qua_nhieu_thuc_the_bi_tu_choi():
    with pytest.raises(DxfError) as info:
        analyze_dxf(SAMPLES / "nha-o-1-tang.dxf", max_entities=10)
    assert "thực thể" in str(info.value)


def test_ban_ve_khong_co_nhan_phong_tra_ve_danh_sach_rong():
    doc = _new_doc()
    _walled_box(doc.modelspace(), 0, 0, 4000, 3000, thickness=100)
    result = analyze_dxf(_save(doc, "khong-nhan.dxf"))
    assert result["plan"]["floors"][0]["rooms"] == []
    assert "no_rooms" in {w["code"] for w in result["warnings"]}


def test_ban_ve_tuong_nam_o_lop_0_van_nhan_dien_phong():
    doc = _new_doc()
    _walled_box(doc.modelspace(), 0, 0, 4000, 4000, thickness=100, layer="0")
    doc.modelspace().add_text("Phòng ngủ 1", dxfattribs={"height": 200}).set_placement((2000, 2000))
    room = analyze_dxf(_save(doc, "lop-0.dxf"))["plan"]["floors"][0]["rooms"][0]
    assert room["area_m2"] == pytest.approx(3.9 * 3.9, rel=0.01)


def test_tuong_o_layer_noi_that_nhan_theo_hinh_dang():
    """Tường vẽ bằng hình chữ nhật kín trên layer nội thất vẫn được nhận (có cảnh báo)."""
    doc = _new_doc()
    _walled_box(doc.modelspace(), 0, 0, 4000, 4000, thickness=100, layer="I-A-FURN-OTLN")
    doc.modelspace().add_text("Phòng ngủ 1", dxfattribs={"height": 200}).set_placement((2000, 2000))
    result = analyze_dxf(_save(doc, "tuong-noi-that.dxf"))
    room = result["plan"]["floors"][0]["rooms"][0]
    assert room["area_m2"] == pytest.approx(3.9 * 3.9, rel=0.01)
    assert "walls_by_shape" in {w["code"] for w in result["warnings"]}


def test_net_trong_block_tren_layer_tuong_la_tuong():
    """Block đặt trên layer tường: nét con ở layer khác (nội thất) vẫn tính là tường."""
    doc = _new_doc()
    blk = doc.blocks.new("KHOI-TUONG")
    _walled_box(blk, 0, 0, 4000, 4000, thickness=100, layer="I-A-FURN-OTLN")
    doc.modelspace().add_blockref("KHOI-TUONG", (0, 0), dxfattribs={"layer": "I-A-WALL-FULL"})
    doc.modelspace().add_text("Phòng ngủ 1", dxfattribs={"height": 200}).set_placement((2000, 2000))
    result = analyze_dxf(_save(doc, "block-tuong.dxf"))
    room = result["plan"]["floors"][0]["rooms"][0]
    assert room["area_m2"] == pytest.approx(3.9 * 3.9, rel=0.01)
    assert "walls_by_shape" not in {w["code"] for w in result["warnings"]}


def test_net_defpoints_khong_phai_tuong():
    doc = _new_doc()
    _walled_box(doc.modelspace(), 0, 0, 4000, 4000, thickness=100, layer="0")
    doc.modelspace().add_line((-3000, 2000), (7000, 2000), dxfattribs={"layer": "Defpoints"})
    doc.modelspace().add_text("Phòng ngủ 1", dxfattribs={"height": 200}).set_placement((2000, 1000))
    room = analyze_dxf(_save(doc, "defpoints.dxf"))["plan"]["floors"][0]["rooms"][0]
    assert room["area_m2"] == pytest.approx(3.9 * 3.9, rel=0.01)


def test_phong_khong_khep_dung_o_luoi_truc():
    """Mặt bằng mở: tường không khép, có lưới trục, phòng dựng theo ô trục chứa nhãn."""
    doc = _new_doc()
    msp = doc.modelspace()
    _axes(msp, xs=(0, 6000, 12000), ys=(0, 5000))
    msp.add_line((0, 0), (12000, 0), dxfattribs={"layer": "TUONG"})
    msp.add_text("Phòng khách", dxfattribs={"height": 200}).set_placement((3000, 2500))
    result = analyze_dxf(_save(doc, "o-truc.dxf"))
    room = result["plan"]["floors"][0]["rooms"][0]
    xs = [p[0] for p in room["polygon"]]
    ys = [p[1] for p in room["polygon"]]
    assert min(xs) == pytest.approx(0, abs=100)
    assert max(xs) == pytest.approx(6000, abs=100)
    assert max(ys) == pytest.approx(5000, abs=100)
    assert room["needs_confirmation"] is True
    codes = {w["code"] for w in result["warnings"]}
    assert "room_axis_cell" in codes
    assert "room_fallback" not in codes


def test_hai_nhan_chung_o_truc_chia_thang():
    """Hai nhãn trong cùng một ô trục: ô chia đôi bằng đường thẳng giữa hai nhãn, không trùng nhau."""
    doc = _new_doc()
    msp = doc.modelspace()
    _axes(msp, xs=(0, 8000), ys=(0, 5000))
    msp.add_line((0, 0), (8000, 0), dxfattribs={"layer": "TUONG"})
    msp.add_text("Phòng khách", dxfattribs={"height": 200}).set_placement((2000, 2500))
    msp.add_text("Bếp", dxfattribs={"height": 200}).set_placement((6000, 2500))
    rooms = {r["name"]: r for r in analyze_dxf(_save(doc, "chung-o.dxf"))["plan"]["floors"][0]["rooms"]}
    khach, bep = rooms["Phòng khách"], rooms["Bếp"]
    assert max(p[0] for p in khach["polygon"]) == pytest.approx(4000, abs=100)
    assert min(p[0] for p in bep["polygon"]) == pytest.approx(4000, abs=100)
    assert khach["area_m2"] == pytest.approx(bep["area_m2"], rel=0.05)


def test_tach_tang_theo_khung_ten_attrib_va_bo_net_lac():
    """Tên tầng nằm trong thuộc tính block khung tên. Các cụm tường rời của cùng một tầng được gom
    theo khung tên; cụm tường ở rất xa mọi khung tên bị bỏ."""
    doc = _new_doc()
    msp = doc.modelspace()
    title = doc.blocks.new("VIEW TITLE")
    title.add_attdef("TILE", (0, 0), dxfattribs={"height": 300})
    for x0, label in ((0, "Phòng khách"), (8000, "Bếp")):  # tầng 1: hai hộp cách nhau 4 m
        _walled_box(msp, x0, 0, x0 + 4000, 4000, thickness=100)
        msp.add_text(label, dxfattribs={"height": 200}).set_placement((x0 + 2000, 2000))
    _walled_box(msp, 40000, 0, 44000, 4000, thickness=100)  # tầng 2
    msp.add_text("Kho", dxfattribs={"height": 200}).set_placement((42000, 2000))
    _walled_box(msp, -150000, 0, -146000, 4000, thickness=100)  # nét lạc ngoài hình
    for x, text in ((6000, "MẶT BẰNG TẦNG 1"), (42000, "MẶT BẰNG TẦNG 2")):
        ref = msp.add_blockref("VIEW TITLE", (x, -2000), dxfattribs={"layer": "I-A-ANNO-TEXT"})
        ref.add_auto_attribs({"TILE": text})
    result = analyze_dxf(_save(doc, "khung-ten.dxf"))
    floors = result["plan"]["floors"]
    assert [f["name"] for f in floors] == ["Tầng 1", "Tầng 2"]
    assert sorted(r["name"] for r in floors[0]["rooms"]) == ["Bếp", "Phòng khách"]
    assert [r["name"] for r in floors[1]["rooms"]] == ["Kho"]
    assert "stray_walls" in {w["code"] for w in result["warnings"]}


def test_cao_do_tu_ky_hieu_cao_do():
    doc = _new_doc()
    _walled_box(doc.modelspace(), 0, 0, 4000, 4000, thickness=100)
    doc.modelspace().add_text("Phòng ngủ 1", dxfattribs={"height": 200}).set_placement((2000, 2000))
    doc.modelspace().add_text("+0.250", dxfattribs={"height": 200}).set_placement((1000, 3000))
    floor = analyze_dxf(_save(doc, "cao-do.dxf"))["plan"]["floors"][0]
    assert floor["elevation_mm"] == pytest.approx(250)


def test_mtext_xuong_dong_doi_thanh_dau_cach():
    doc = _new_doc()
    _walled_box(doc.modelspace(), 0, 0, 4000, 4000, thickness=100)
    doc.modelspace().add_mtext("PHÒNG ĂN\\PVIP", dxfattribs={"char_height": 200, "insert": (2000, 2000)})
    room = analyze_dxf(_save(doc, "mtext.dxf"))["plan"]["floors"][0]["rooms"][0]
    assert room["name"] == "PHÒNG ĂN VIP"


def _axes(msp, xs, ys, layer="I-A-GRID-LINE"):
    """Lưới trục: đường đứng tại các x, đường ngang tại các y, kéo dài 1 m ra ngoài."""
    for x in xs:
        msp.add_line((x, ys[0] - 1000), (x, ys[-1] + 1000), dxfattribs={"layer": layer})
    for y in ys:
        msp.add_line((xs[0] - 1000, y), (xs[-1] + 1000, y), dxfattribs={"layer": layer})


# ---------------------------------------------------------------- hỗ trợ
def _new_doc(units: int = ez_units.MM):
    doc = ezdxf.new("R2013", setup=True)
    doc.units = units
    return doc


def _walled_box(msp, x0, y0, x1, y1, thickness, layer="TUONG"):
    """Bốn tường dày tạo hộp kín. Mỗi tường là một polyline khép kín hình chữ nhật."""
    h = thickness / 2
    rects = [
        (x0 - h, y0 - h, x1 + h, y0 + h),  # dưới
        (x1 - h, y0 - h, x1 + h, y1 + h),  # phải
        (x0 - h, y1 - h, x1 + h, y1 + h),  # trên
        (x0 - h, y0 - h, x0 + h, y1 + h),  # trái
    ]
    for xa, ya, xb, yb in rects:
        pts = [(xa, ya), (xb, ya), (xb, yb), (xa, yb)]
        msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": layer})


def _save(doc, name: str) -> Path:
    TMP_DIR.mkdir(exist_ok=True)
    path = TMP_DIR / name
    doc.saveas(str(path))
    return path
