"""Dựng phòng từ vùng khép kín: cửa sổ đóng khe tường, nối khe thẳng hàng/góc hở, chia vùng nhiều nhãn, lọc nhãn rác."""

from __future__ import annotations

from pathlib import Path

import ezdxf

from app.analysis.dxf_reader import analyze_dxf
from app.analysis.room_types import is_room_label

TMP_DIR = Path(__file__).resolve().parent / ".tmp_dxf"


def _save(doc, name: str) -> Path:
    TMP_DIR.mkdir(exist_ok=True)
    path = TMP_DIR / name
    doc.saveas(str(path))
    return path


def _doc():
    doc = ezdxf.new("R2013", setup=True)
    doc.units = 4
    return doc


def _wall(msp, x0, y0, x1, y1):
    msp.add_lwpolyline([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], close=True, dxfattribs={"layer": "TUONG"})


def _text(msp, s, x, y):
    msp.add_text(s, dxfattribs={"height": 200, "layer": "I-A-ANNO-TEXT"}).set_placement((x, y))


def _rooms(result):
    return result["plan"]["floors"][0]["rooms"]


def test_nhan_chu_thich_ban_ve_khong_phai_phong():
    assert not is_room_label("MẶT BẰNG TRẦN BẾP")
    assert not is_room_label("đèn chùm phòng khách")
    assert is_room_label("PHÒNG BẾP")
    assert is_room_label("Phòng khách")


def test_khe_thang_hang_duoc_noi_khi_phong_ho():
    doc = _doc()
    msp = doc.modelspace()
    # Phòng 6 x 5 m, tường dưới có khe 2 m (lối đi không có ký hiệu cửa).
    _wall(msp, 0, 0, 2000, 200)
    _wall(msp, 4000, 0, 6000, 200)
    _wall(msp, 0, 4800, 6000, 5000)
    _wall(msp, 0, 0, 200, 5000)
    _wall(msp, 5800, 0, 6000, 5000)
    _text(msp, "Phòng làm việc", 3000, 2500)
    result = analyze_dxf(_save(doc, "khe-thang-hang.dxf"))
    room = _rooms(result)[0]
    assert "polygon" not in room["assumed_fields"]
    assert room["needs_confirmation"] is True
    assert 20 < room["area_m2"] < 30
    assert any(w["code"] == "room_gap_bridged" for w in result["warnings"])


def test_goc_ho_duoc_noi_vao_tuong_vuong_goc():
    doc = _doc()
    msp = doc.modelspace()
    _wall(msp, 0, 0, 5000, 200)  # tường dưới dừng cách tường phải 500 mm
    _wall(msp, 5500, 0, 5700, 5000)
    _wall(msp, 0, 4800, 5700, 5000)
    _wall(msp, 0, 0, 200, 5000)
    _text(msp, "Phòng họp", 2500, 2500)
    room = _rooms(analyze_dxf(_save(doc, "goc-ho.dxf")))[0]
    assert "polygon" not in room["assumed_fields"]
    assert room["area_m2"] < 30


def test_hai_nhan_chung_mot_vung_duoc_chia_moi_nhan_mot_phong():
    doc = _doc()
    msp = doc.modelspace()
    _wall(msp, 0, 0, 10000, 200)
    _wall(msp, 0, 2800, 10000, 3000)
    _wall(msp, 0, 0, 200, 3000)
    _wall(msp, 9800, 0, 10000, 3000)
    _text(msp, "Hành lang", 2000, 1500)
    _text(msp, "Hành lang", 8000, 1500)
    result = _rooms(analyze_dxf(_save(doc, "chia-vung.dxf")))
    assert len(result) == 2
    assert all(r["needs_confirmation"] for r in result)
    assert abs(result[0]["area_m2"] - result[1]["area_m2"]) < 2


def test_phong_co_cua_ho_khong_tran_ra_hanh_lang():
    """Phòng trên, hành lang dưới, tường ngăn có khe 1,3 m (cửa không có cánh để đóng): phòng giữ đúng hình chữ nhật."""
    doc = _doc()
    msp = doc.modelspace()
    _wall(msp, 0, 0, 10000, 200)  # tường dưới hành lang
    _wall(msp, 0, 0, 200, 8000)
    _wall(msp, 9800, 0, 10000, 8000)
    _wall(msp, 0, 7800, 10000, 8000)
    _wall(msp, 0, 2900, 4000, 3100)  # tường ngăn phòng/hành lang, hở 1,3 m rồi tiếp
    _wall(msp, 5300, 2900, 10000, 3100)
    _text(msp, "Hành lang", 5000, 1500)
    _text(msp, "Phòng giám đốc", 5000, 5500)
    rooms = {r["name"]: r for r in _rooms(analyze_dxf(_save(doc, "phong-ho-cua.dxf")))}
    # Phòng trên: khoảng 9,6 x 4,7 = 45 m2; hành lang dưới: 9,6 x 2,7 = 26 m2.
    assert 40 < rooms["Phòng giám đốc"]["area_m2"] < 50
    assert 22 < rooms["Hành lang"]["area_m2"] < 30


def test_cao_do_chi_lay_ky_hieu_trong_tam_mat_bang():
    """Ký hiệu +4.820 ở bản vẽ chi tiết xa mặt bằng không được gán cho tầng; tầng trên giả định = tầng dưới + 3600."""
    doc = _doc()
    msp = doc.modelspace()
    _wall(msp, 0, 0, 6000, 200)
    _wall(msp, 0, 4800, 6000, 5000)
    _wall(msp, 0, 0, 200, 5000)
    _wall(msp, 5800, 0, 6000, 5000)
    _text(msp, "Phòng A", 3000, 2500)
    _text(msp, "+0.250", 1000, 1000)
    _text(msp, "+4.820", -80000, 1000)  # bản vẽ chi tiết ngoài mặt bằng
    _text(msp, "MẶT BẰNG TẦNG 1", 3000, -1500)
    for x0 in (30000,):
        _wall(msp, x0, 0, x0 + 6000, 200)
        _wall(msp, x0, 4800, x0 + 6000, 5000)
        _wall(msp, x0, 0, x0 + 200, 5000)
        _wall(msp, x0 + 5800, 0, x0 + 6000, 5000)
    _text(msp, "Phòng B", 33000, 2500)
    _text(msp, "MẶT BẰNG TẦNG 2", 33000, -1500)
    result = analyze_dxf(_save(doc, "cao-do.dxf"))
    floors = result["plan"]["floors"]
    assert floors[0]["elevation_mm"] == 250.0
    assert floors[1]["elevation_mm"] == 3850.0
    assert "elevation_mm" in floors[1]["assumed_fields"]


def test_kich_thuoc_xa_mat_bang_bi_bo():
    """Kích thước ở bản vẽ chi tiết xa mặt bằng không được đưa vào tầng (tránh đường chéo dài); kích thước trong mặt bằng giữ nguyên."""
    doc = _doc()
    msp = doc.modelspace()
    _wall(msp, 0, 0, 6000, 200)
    _wall(msp, 0, 4800, 6000, 5000)
    _wall(msp, 0, 0, 200, 5000)
    _wall(msp, 5800, 0, 6000, 5000)
    _text(msp, "Phòng A", 3000, 2500)
    msp.add_linear_dim(base=(0, -800), p1=(0, 0), p2=(6000, 0)).render()
    msp.add_linear_dim(base=(-90000, -800), p1=(-90000, 0), p2=(-84000, 0)).render()
    dims = analyze_dxf(_save(doc, "dim-far.dxf"))["plan"]["floors"][0]["dimensions"]
    assert len(dims) == 1
    assert max(abs(dims[0]["p1"][0]), abs(dims[0]["p2"][0])) < 10000


def test_kich_thuoc_dung_hai_diem_do_lech_ngang_khong_ve_cheo():
    """Kích thước đứng có hai điểm đo lệch x: đầu vẽ phải thẳng đứng, không nối chéo hai điểm."""
    doc = _doc()
    msp = doc.modelspace()
    _wall(msp, 0, 0, 6000, 200)
    _wall(msp, 0, 4800, 6000, 5000)
    _wall(msp, 0, 0, 200, 5000)
    _wall(msp, 5800, 0, 6000, 5000)
    _text(msp, "Phòng A", 3000, 2500)
    msp.add_linear_dim(base=(-1500, 0), p1=(-1000, 0), p2=(0, 5000), angle=90).render()
    dims = analyze_dxf(_save(doc, "dim-skew.dxf"))["plan"]["floors"][0]["dimensions"]
    assert dims
    for d in dims:
        assert abs(d["p1"][0] - d["p2"][0]) < 1.0 or abs(d["p1"][1] - d["p2"][1]) < 1.0
