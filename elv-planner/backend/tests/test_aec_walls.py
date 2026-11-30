"""Tường AEC đọc từ AutoCAD (khung bao) đưa vào bộ đọc DXF: làm sạch khung và thay thế tường tự nhận."""

from __future__ import annotations

from pathlib import Path

import ezdxf

from app.analysis.aec_walls import MAX_WALL_THICKNESS_MM, clean_boxes
from app.analysis.dxf_reader import analyze_dxf

TMP_DIR = Path(__file__).resolve().parent / ".tmp_dxf"


def _save(doc, name: str) -> Path:
    TMP_DIR.mkdir(exist_ok=True)
    path = TMP_DIR / name
    doc.saveas(str(path))
    return path


def _box_room(x=0.0, y=0.0, w=4000.0, h=4000.0, t=200.0):
    """Bốn khung tường dày t bao quanh phòng w x h (bỏ tâm), như AutoCAD báo cho bốn AecDbWall."""
    return [
        (x - t, y - t, x + w + t, y), (x - t, y + h, x + w + t, y + h + t),
        (x - t, y, x, y + h), (x + w, y, x + w + t, y + h),
    ]


def test_bo_khung_trung_do_block_chen_hai_lan():
    boxes = _box_room()
    rects, skipped = clean_boxes(boxes + boxes)
    assert len(rects) == 4
    assert skipped == 0  # trùng hoàn toàn không tính là khung bị bỏ


def test_bo_khung_qua_day_va_qua_mong():
    fat = (0, 0, MAX_WALL_THICKNESS_MM + 500, MAX_WALL_THICKNESS_MM + 500)  # khung phình của tường xiên
    line = (0, 0, 5000, 5)  # quá mỏng
    rects, skipped = clean_boxes([fat, line, (0, 0, 3000, 200)])
    assert rects == [(0.0, 0.0, 3000.0, 200.0)]
    assert skipped == 2


def test_khung_sai_dinh_dang_bi_bo():
    rects, skipped = clean_boxes([("a", 1, 2, 3), (0, 0, 3000), (0, 0, 3000, 200)])
    assert len(rects) == 1
    assert skipped == 2


def test_dao_toa_do_van_ra_cung_khung():
    rects, _ = clean_boxes([(3000, 200, 0, 0)])
    assert rects == [(0.0, 0.0, 3000.0, 200.0)]


def _dxf_chi_co_nhan_phong():
    doc = ezdxf.new("R2013", setup=True)
    doc.units = 4
    msp = doc.modelspace()
    msp.add_text("Phòng khách", dxfattribs={"height": 200, "layer": "I-A-ANNO-TEXT"}).set_placement((2000, 2000))
    return doc


def test_khung_tuong_thay_the_tuong_tu_nhan_va_khep_phong():
    path = _save(_dxf_chi_co_nhan_phong(), "chi-co-nhan.dxf")
    result = analyze_dxf(path, wall_boxes=_box_room())
    floor = result["plan"]["floors"][0]
    assert len(floor["walls"]) == 4
    assert any(w["code"] == "walls_from_autocad" for w in result["warnings"])
    room = floor["rooms"][0]
    assert room["name"].lower().startswith("phòng khách")
    # Phòng thông thủy 4000 x 4000 = 16 m2 (tường dày 200 nằm ngoài khung phòng).
    assert 14.0 <= room["area_m2"] <= 17.0


def test_khong_co_khung_hop_le_thi_giu_cach_doc_cu():
    path = _save(_dxf_chi_co_nhan_phong(), "chi-co-nhan-2.dxf")
    result = analyze_dxf(path, wall_boxes=[(0, 0, 5000, 5000)])  # khung quá dày: bị bỏ hết
    assert not any(w["code"] == "walls_from_autocad" for w in result["warnings"])


def _dxf_block_tuong_chi_co_cot():
    """Giống VinFast: block trên lớp tường nhưng bên trong chỉ có cột (tường AEC không nằm trong DXF)."""
    doc = _dxf_chi_co_nhan_phong()
    blk = doc.blocks.new("KHOI_TUONG_AEC")
    blk.add_lwpolyline([(0, 0), (230, 0), (230, 235), (0, 235)], close=True, dxfattribs={"layer": "I-S-ColS"})
    doc.modelspace().add_blockref("KHOI_TUONG_AEC", (1000, 1000), dxfattribs={"layer": "I-A-WALL-FULL"})
    return doc


def test_canh_bao_tuong_aec_bi_mat_khi_block_tuong_chi_co_cot():
    path = _save(_dxf_block_tuong_chi_co_cot(), "aec-mat-tuong.dxf")
    # Có khung tường nên phân tích không lỗi; cảnh báo chỉ hiện khi CHƯA có khung tường đính kèm.
    with_boxes = analyze_dxf(path, wall_boxes=_box_room())
    assert not any(w["code"] == "aec_walls_missing" for w in with_boxes["warnings"])
    result = analyze_dxf(path)
    assert any(w["code"] == "aec_walls_missing" for w in result["warnings"])


def test_khong_canh_bao_khi_block_tuong_co_net_tuong():
    doc = _dxf_chi_co_nhan_phong()
    blk = doc.blocks.new("KHOI_TUONG_THUONG")
    for xa, ya, xb, yb in [(-100, -100, 4100, 100), (3900, -100, 4100, 4100), (-100, 3900, 4100, 4100),
                           (-100, -100, 100, 4100)]:
        blk.add_lwpolyline([(xa, ya), (xb, ya), (xb, yb), (xa, yb)], close=True, dxfattribs={"layer": "0"})
    doc.modelspace().add_blockref("KHOI_TUONG_THUONG", (0, 0), dxfattribs={"layer": "I-A-WALL-FULL"})
    result = analyze_dxf(_save(doc, "block-tuong-co-net.dxf"))
    assert not any(w["code"] == "aec_walls_missing" for w in result["warnings"])


def test_cua_hep_hon_300_bi_bo_de_ket_qua_qua_kiem_tra_dinh_dang():
    """Mảnh khung cửa rộng 15-250 mm làm cả mặt bằng bị từ chối 422 (định dạng đòi cửa từ 300 mm)."""
    from types import SimpleNamespace

    from app.analysis.dxf_reader import MIN_OPENING_MM, _openings

    wall = {"id": "W-F1-001", "p1": [0.0, 0.0], "p2": [5000.0, 0.0], "thickness_mm": 200.0}
    floor = SimpleNamespace(door_blocks=[])
    doors = [
        ((500.0, 0.0), 150.0, ((500.0, 0.0), (1500.0, 0.0))),   # hẹp: bỏ
        ((3000.0, 0.0), 900.0, ((3000.0, 0.0), (4000.0, 0.0))),  # cửa thật: giữ
    ]
    warnings: list[dict] = []
    out = _openings("F1", floor, doors, [wall], warnings, barriers=[])
    assert [o["width_mm"] for o in out] == [900.0]
    assert all(o["width_mm"] >= MIN_OPENING_MM for o in out)
    assert any(w["code"] == "opening_too_narrow" for w in warnings)


def test_khong_truyen_khung_thi_hanh_vi_khong_doi():
    path = _save(_dxf_chi_co_nhan_phong(), "chi-co-nhan-3.dxf")
    result = analyze_dxf(path)
    assert not any(w["code"] == "walls_from_autocad" for w in result["warnings"])
