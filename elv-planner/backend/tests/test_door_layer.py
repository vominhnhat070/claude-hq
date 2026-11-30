"""Lớp cửa của bộ đọc DXF: vách kính, cánh cửa, cửa sổ vẽ bằng block con, cửa ở bản vẽ chi tiết ngoài mặt bằng.

Bối cảnh: bản vẽ VinFast đặt cửa, vách kính hành lang và ô cửa sổ trong MỘT block trên lớp I-A-DOOR. Vách kính là
polyline chữ nhật dày 10 mm, cánh cửa cũng là polyline mỏng nhưng một đầu ở bản lề của cung cửa và dài bằng bán kính cung.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import ezdxf

from app.analysis.dxf_reader import _dedupe_openings, _window_box, analyze_dxf

TMP_DIR = Path(__file__).resolve().parent / ".tmp_dxf"


def _save(doc, name: str) -> Path:
    TMP_DIR.mkdir(exist_ok=True)
    path = TMP_DIR / name
    doc.saveas(str(path))
    return path


def _thin(msp_or_blk, x0, y0, x1, y1, layer="I-A-DOOR"):
    msp_or_blk.add_lwpolyline([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], close=True, dxfattribs={"layer": layer})


def _room_walls(msp, w=6000, h=5000, t=200):
    for xa, ya, xb, yb in [(0, 0, w, t), (0, h - t, w, h), (0, 0, t, h), (w - t, 0, w, h)]:
        msp.add_lwpolyline([(xa, ya), (xb, ya), (xb, yb), (xa, yb)], close=True, dxfattribs={"layer": "TUONG"})
    msp.add_text("Phòng làm việc", dxfattribs={"height": 200, "layer": "I-A-ANNO-TEXT"}).set_placement((3000, 2500))


def _doc():
    doc = ezdxf.new("R2013", setup=True)
    doc.units = 4
    return doc


def test_polyline_mong_dai_khong_co_ban_le_la_vach_kinh():
    doc = _doc()
    msp = doc.modelspace()
    _room_walls(msp)
    _thin(msp, 1000, 2400, 4000, 2410)  # vách kính dài 3 m, 10 mm dày
    result = analyze_dxf(_save(doc, "vach-kinh.dxf"))
    floor = result["plan"]["floors"][0]
    glass = [w for w in floor["walls"] if w["material"] == "vach_nhe"]
    assert len(glass) == 1
    assert glass[0]["needs_confirmation"] is True
    assert any(w["code"] == "glass_walls" for w in result["warnings"])


def test_canh_cua_co_ban_le_tai_tam_cung_khong_bi_nhan_thanh_vach_kinh():
    doc = _doc()
    msp = doc.modelspace()
    _room_walls(msp)
    # Cánh cửa 900 mm: một đầu ở tâm cung bán kính 900.
    _thin(msp, 2000, 190, 2900, 200)
    msp.add_arc((2900, 195), 900, 180, 270, dxfattribs={"layer": "I-A-DOOR"})
    result = analyze_dxf(_save(doc, "canh-cua.dxf"))
    walls = result["plan"]["floors"][0]["walls"]
    assert not [w for w in walls if w["material"] == "vach_nhe"]


def test_vach_kinh_ket_thuc_o_ban_le_van_la_vach_kinh_vi_dai_hon_ban_kinh():
    """Cửa gắn vào đầu vách kính: bản lề trùng đầu vách nhưng vách dài 4 m, cung chỉ 775 mm."""
    doc = _doc()
    msp = doc.modelspace()
    _room_walls(msp)
    _thin(msp, 500, 2400, 4500, 2410)
    msp.add_arc((4500, 2405), 775, 270, 360, dxfattribs={"layer": "I-A-DOOR"})
    result = analyze_dxf(_save(doc, "kinh-gan-cua.dxf"))
    glass = [w for w in result["plan"]["floors"][0]["walls"] if w["material"] == "vach_nhe"]
    assert len(glass) == 1


def test_block_con_mong_trong_block_cua_la_cua_so():
    doc = _doc()
    win = doc.blocks.new("O_THOANG")
    _thin(win, 0, 0, 1200, 120, layer="0")
    win.add_line((0, 60), (1200, 60), dxfattribs={"layer": "0"})
    # Tên block ngẫu nhiên như bản vẽ thật (tên chứa "cua" thì bộ đọc coi là block cửa và không mở ra).
    door_blk = doc.blocks.new("BLOCK_A1")
    door_blk.add_blockref("O_THOANG", (1500, 4800 - 100))
    msp = doc.modelspace()
    _room_walls(msp)
    msp.add_blockref("BLOCK_A1", (0, 0), dxfattribs={"layer": "I-A-DOOR"})
    result = analyze_dxf(_save(doc, "cua-so-block-con.dxf"))
    openings = result["plan"]["floors"][0]["openings"]
    windows = [o for o in openings if o["kind"] == "cua_so"]
    assert len(windows) == 1
    assert windows[0]["width_mm"] == 1200.0


def test_hinh_vuong_hoac_qua_dai_khong_phai_cua_so():
    doc = _doc()
    square = doc.blocks.new("VUONG")
    _thin(square, 0, 0, 850, 850, layer="0")
    huge = doc.blocks.new("DAI")
    _thin(huge, 0, 0, 9000, 100, layer="0")
    msp = doc.modelspace()
    sq = msp.add_blockref("VUONG", (0, 0))
    hg = msp.add_blockref("DAI", (0, 0))
    assert _window_box(sq) is None
    assert _window_box(hg) is None


def test_cua_o_ban_ve_chi_tiet_xa_mat_bang_bi_bo():
    doc = _doc()
    msp = doc.modelspace()
    _room_walls(msp)
    # Cửa đi ở vùng chi tiết cách mặt bằng 80 m.
    _thin(msp, -80000, 0, -79100, 10)
    msp.add_arc((-79100, 5), 900, 180, 270, dxfattribs={"layer": "I-A-DOOR"})
    result = analyze_dxf(_save(doc, "cua-chi-tiet.dxf"))
    assert any(w["code"] == "door_outside_floor" for w in result["warnings"])
    assert not result["plan"]["floors"][0]["openings"]


def _opening(oid, x, y, width, kind="cua_di"):
    return {"id": oid, "kind": kind, "wall_id": "W", "center_mm": [x, y], "width_mm": width,
            "role": "phu", "confidence": 0.8, "assumed_fields": []}


def test_gop_cua_chong_len_nhau_giu_cai_rong_nhat():
    out = _dedupe_openings([_opening("a", 1000, 0, 400), _opening("b", 1100, 0, 900), _opening("c", 5000, 0, 900)])
    assert sorted(o["width_mm"] for o in out) == [900, 900]
    assert {o["center_mm"][0] for o in out} == {1100, 5000}


def test_cua_doi_hai_canh_khong_bi_gop():
    out = _dedupe_openings([_opening("a", 1000, 0, 775), _opening("b", 2550, 0, 775)])
    assert len(out) == 2


def test_khac_loai_khong_gop():
    out = _dedupe_openings([_opening("a", 1000, 0, 900, "cua_di"), _opening("b", 1000, 0, 1200, "cua_so")])
    assert len(out) == 2


def test_openings_nhan_san_khong_co_windows():
    from app.analysis.dxf_reader import _openings

    wall = {"id": "W-F1-001", "p1": [0.0, 0.0], "p2": [5000.0, 0.0], "thickness_mm": 200.0}
    assert _openings("F1", SimpleNamespace(door_blocks=[]), [], [wall], [], barriers=[]) == []
