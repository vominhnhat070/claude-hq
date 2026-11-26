"""Mở block đệ quy khi đọc DXF và phạm vi bản vẽ chống ngoại lai (bước 1 và 6 của kế hoạch đọc mọi bản vẽ).

Bối cảnh: bản vẽ thi công thật (VinFast) đặt tường, cửa, cột trong BLOCK lồng nhau, nét trong block ở layer "0"
(theo quy ước AutoCAD, nét layer 0 lấy layer của INSERT). Trước đây bộ đọc không mở block nên chỉ thấy vài mảnh
tường rời. Viết test trước khi sửa mã (TDD).
"""

from __future__ import annotations

from pathlib import Path

import ezdxf
import pytest

from app.analysis.dxf_reader import _flatten, _raw_extent, analyze_dxf

TMP_DIR = Path(__file__).resolve().parent / ".tmp_dxf"


def _save(doc, name: str) -> Path:
    TMP_DIR.mkdir(exist_ok=True)
    path = TMP_DIR / name
    doc.saveas(str(path))
    return path


def _wall_block(doc, name: str, w: float = 4000, h: float = 4000, t: float = 100):
    """Block chứa bốn tường dày, nét ở layer 0 (sẽ lấy layer của INSERT)."""
    blk = doc.blocks.new(name)
    half = t / 2
    for xa, ya, xb, yb in [
        (-half, -half, w + half, half), (w - half, -half, w + half, h + half),
        (-half, h - half, w + half, h + half), (-half, -half, half, h + half),
    ]:
        blk.add_lwpolyline([(xa, ya), (xb, ya), (xb, yb), (xa, yb)], close=True, dxfattribs={"layer": "0"})
    return blk


def test_tuong_trong_block_layer_0_lay_layer_cua_insert():
    doc = ezdxf.new("R2013", setup=True)
    doc.units = 4
    _wall_block(doc, "TUONG_KHOI")
    msp = doc.modelspace()
    msp.add_blockref("TUONG_KHOI", (1000, 500), dxfattribs={"layer": "I-A-WALL-FULL"})
    msp.add_text("Phòng khách", dxfattribs={"height": 200, "layer": "I-A-ANNO-TEXT"}).set_placement((3000, 2500))
    result = analyze_dxf(_save(doc, "tuong-trong-block.dxf"))
    floor = result["plan"]["floors"][0]
    assert len(floor["walls"]) == 4
    room = floor["rooms"][0]
    assert room["name"] == "Phòng khách"
    assert room["area_m2"] == pytest.approx(3.9 * 3.9, rel=0.02)  # tường dày 100 mm: thông thủy 3,9 x 3,9 m
    assert "room_fallback" not in {w["code"] for w in result["warnings"]}


def test_block_long_nhau_duoc_mo_het_cap():
    doc = ezdxf.new("R2013", setup=True)
    inner = doc.blocks.new("TRONG")
    inner.add_line((0, 0), (1000, 0), dxfattribs={"layer": "0"})
    outer = doc.blocks.new("NGOAI")
    outer.add_blockref("TRONG", (500, 0), dxfattribs={"layer": "0"})
    msp = doc.modelspace()
    msp.add_blockref("NGOAI", (0, 0), dxfattribs={"layer": "I-A-WALL-FULL"})
    flat, skipped = _flatten(list(msp))
    lines = [e for e in flat if e.dxftype() == "LINE"]
    assert skipped == 0
    assert len(lines) == 1
    assert lines[0].dxf.layer == "I-A-WALL-FULL"
    assert tuple(lines[0].dxf.start)[:2] == pytest.approx((500, 0))  # tọa độ đã được biến đổi theo INSERT


def test_block_noi_that_bi_bo_qua_de_khong_phinh_ra():
    doc = ezdxf.new("R2013", setup=True)
    blk = doc.blocks.new("GHE")
    for i in range(50):
        blk.add_line((i, 0), (i, 100), dxfattribs={"layer": "0"})
    msp = doc.modelspace()
    msp.add_blockref("GHE", (0, 0), dxfattribs={"layer": "I-A-FURN-OTLN"})
    msp.add_blockref("GHE", (500, 0), dxfattribs={"layer": "I-A-SANR-FIXT"})
    flat, _skipped = _flatten(list(msp))
    assert [e for e in flat if e.dxftype() == "LINE"] == []


def test_block_cua_ten_cua_van_giu_nguyen_la_insert():
    """Block tên 'CUA...' vẫn là INSERT (logic cửa cũ dựa vào điểm đặt), không bị bung."""
    doc = ezdxf.new("R2013", setup=True)
    blk = doc.blocks.new("CUA_DI_900")
    blk.add_line((0, 0), (900, 0))
    msp = doc.modelspace()
    msp.add_blockref("CUA_DI_900", (100, 100), dxfattribs={"layer": "I-A-DOOR"})
    flat, _ = _flatten(list(msp))
    assert [e.dxftype() for e in flat] == ["INSERT"]


def test_block_loi_khong_lam_hong_ca_ban_ve():
    doc = ezdxf.new("R2013", setup=True)
    msp = doc.modelspace()
    msp.add_line((0, 0), (1000, 0), dxfattribs={"layer": "I-A-WALL-FULL"})
    msp.add_blockref("KHONG_TON_TAI", (0, 0), dxfattribs={"layer": "I-A-WALL-FULL"})
    flat, skipped = _flatten(list(msp))
    assert skipped == 1
    assert [e.dxftype() for e in flat] == ["LINE"]


def test_pham_vi_ban_ve_bo_qua_vai_net_lac_rat_xa():
    doc = ezdxf.new("R2013", setup=True)
    msp = doc.modelspace()
    for i in range(100):
        msp.add_line((i * 100, 0), (i * 100 + 100, 5000))
    msp.add_line((0, 0), (5_000_000, 0))  # một nét lạc rất xa (như mũi tên Bắc đặt nhầm chỗ)
    extent = _raw_extent(list(msp))
    assert 9000 <= extent <= 12000


def test_pham_vi_ban_ve_it_diem_van_dung_nhu_cu():
    doc = ezdxf.new("R2013", setup=True)
    msp = doc.modelspace()
    msp.add_line((0, 0), (4000, 0))
    msp.add_line((0, 0), (0, 3000))
    assert _raw_extent(list(msp)) == pytest.approx(4000)


def test_layer_tuong_chi_vai_net_nho_khong_che_het_tuong_o_layer_khac():
    """Bản vẽ thật: layer WALL chỉ có vài nét cột nhỏ, tường thật vẽ ở layer 0. Không được chỉ nhận vài nét nhỏ đó."""
    doc = ezdxf.new("R2013", setup=True)
    doc.units = 4
    msp = doc.modelspace()
    h = 100
    for xa, ya, xb, yb in [
        (-h, -h, 4000 + h, h), (4000 - h, -h, 4000 + h, 4000 + h),
        (-h, 4000 - h, 4000 + h, 4000 + h), (-h, -h, h, 4000 + h),
    ]:
        msp.add_lwpolyline([(xa, ya), (xb, ya), (xb, yb), (xa, yb)], close=True, dxfattribs={"layer": "0"})
    # một cột nhỏ ở layer WALL (70 x 60 mm) làm layer này "có mặt" nhưng gần như không có hình tường
    msp.add_lwpolyline([(500, 500), (570, 500), (570, 560), (500, 560)], close=True,
                       dxfattribs={"layer": "I-A-WALL-FULL"})
    msp.add_text("Phòng khách", dxfattribs={"height": 200, "layer": "I-A-ANNO-TEXT"}).set_placement((2000, 2000))
    floor = analyze_dxf(_save(doc, "layer-tuong-it-net.dxf"))["plan"]["floors"][0]
    assert len(floor["walls"]) >= 4
    # tường dày 200 mm quanh hộp 4000 x 4000 (tâm tường): thông thủy 3,8 x 3,8 m
    assert floor["rooms"][0]["area_m2"] == pytest.approx(3.8 * 3.8, rel=0.03)


def test_net_do_dac_o_layer_furn_khong_bi_nhan_thanh_tuong():
    doc = ezdxf.new("R2013", setup=True)
    doc.units = 4
    msp = doc.modelspace()
    # hai cặp nét song song cách nhau 300 mm trên layer đồ đạc: trước đây bị ghép thành tường dày
    for y in (0, 300):
        msp.add_line((0, y), (3000, y), dxfattribs={"layer": "I-A-FURN-OTLN"})
    msp.add_line((0, 5000), (4000, 5000), dxfattribs={"layer": "I-A-WALL-FULL"})
    walls = analyze_dxf(_save(doc, "furn-khong-phai-tuong.dxf"))["plan"]["floors"][0]["walls"]
    assert len(walls) == 1


def test_don_vi_khong_bi_bao_nghi_ngo_vi_vat_the_lac_xa():
    """Bản vẽ mm đúng, có vật thể lạc cách 5 km: không được báo units_suspect."""
    doc = ezdxf.new("R2013", setup=True)
    doc.units = 4
    msp = doc.modelspace()
    for i in range(120):
        msp.add_line((i * 100, 0), (i * 100 + 100, 4000), dxfattribs={"layer": "I-A-WALL-FULL"})
    msp.add_line((0, 0), (5_000_000, 0), dxfattribs={"layer": "0"})
    msp.add_linear_dim(base=(0, -800), p1=(0, 0), p2=(4000, 0)).render()
    result = analyze_dxf(_save(doc, "vat-the-lac-xa.dxf"))
    codes = {w["code"] for w in result["warnings"]}
    assert "units_suspect" not in codes
    assert "units_corrected" not in codes
    assert result["scale"]["assumed"] is False
