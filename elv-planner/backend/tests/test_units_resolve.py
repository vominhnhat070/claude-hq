"""Kiểm tra chéo đơn vị DXF: INSUNITS khai báo phải khớp với dữ liệu thật (số đo kích thước, phạm vi bản vẽ).

Ca gốc: bản vẽ căn hộ vẽ bằng mm nhưng khai báo INSUNITS = 1 (inch). Trước đây hệ thống nhân 25,4 nên mọi số
đo phóng to 25,4 lần (2370 mm thành 60.198 mm). Viết test trước khi sửa mã (TDD).
"""

from __future__ import annotations

from pathlib import Path

import ezdxf
import pytest

from app.analysis.dxf_reader import analyze_dxf
from app.analysis.units import resolve_units

TMP_DIR = Path(__file__).resolve().parent / ".tmp_dxf"

# Số đo thật đọc từ bản vẽ căn hộ (mm) và phạm vi khung A3 1/100.
DIMS_MM = [2370, 5150, 1170, 10290, 18980, 5130, 5090, 9080, 19300, 3040, 3470, 6510, 4360]
EXTENT_A3_100 = 42000.0


def test_inch_khai_bao_nhung_du_lieu_la_mm_thi_sua_ve_mm():
    r = resolve_units(1, EXTENT_A3_100, DIMS_MM)
    assert r.factor == pytest.approx(1.0)
    assert r.status == "sua_lai"
    assert r.assumed is True
    assert r.declared_factor == pytest.approx(25.4)


def test_mm_khai_bao_dung_thi_giu_nguyen_va_khong_gia_dinh():
    r = resolve_units(4, EXTENT_A3_100, DIMS_MM)
    assert r.factor == pytest.approx(1.0)
    assert r.status == "khai_bao"
    assert r.assumed is False


def test_inch_that_su_van_duoc_giu():
    """Nhà 40 ft x 30 ft vẽ bằng inch: số đo 96..480 inch, phạm vi 480 inch. Khai báo inch hợp lý, không sửa."""
    dims_inch = [96, 120, 144, 180, 240, 480]
    r = resolve_units(1, 480.0, dims_inch)
    assert r.factor == pytest.approx(25.4)
    assert r.status == "khai_bao"
    assert r.assumed is False


def test_khai_bao_mm_nhung_du_lieu_la_met_thi_sua_ve_met():
    dims_m = [3.5, 4.2, 5.0, 2.4, 6.1]
    r = resolve_units(4, 12.0, dims_m)
    assert r.factor == pytest.approx(1000.0)
    assert r.status == "sua_lai"
    assert r.assumed is True


def test_khai_bao_met_nhung_du_lieu_la_mm_thi_sua_ve_mm():
    r = resolve_units(6, 16000.0, [3500, 4200, 5000, 2400])
    assert r.factor == pytest.approx(1.0)
    assert r.status == "sua_lai"


def test_khong_co_bang_chung_thi_tin_khai_bao():
    r = resolve_units(1, 0.0, [])
    assert r.factor == pytest.approx(25.4)
    assert r.status == "khai_bao"
    assert r.assumed is False


def test_khong_co_phuong_an_nao_hop_ly_thi_giu_khai_bao_va_nghi_ngo():
    """Số đo vô lý ở mọi đơn vị: giữ khai báo nhưng báo nghi ngờ để người dùng xác nhận."""
    r = resolve_units(4, 5e9, [5e9, 6e9, 7e9])
    assert r.factor == pytest.approx(1.0)
    assert r.status == "nghi_ngo"


def test_chi_mot_so_do_khong_du_de_ket_luan_theo_so_do_nhung_van_dung_pham_vi():
    """Một số đo lẻ chưa đủ tin, nhưng phạm vi 42000 x 25,4 = 1067 m vô lý nên vẫn sửa nếu mm hợp lý."""
    r = resolve_units(1, EXTENT_A3_100, [2370])
    assert r.factor == pytest.approx(1.0)
    assert r.status == "sua_lai"


def test_insunits_0_dung_so_do_de_doan():
    r = resolve_units(0, 12.0, [3.5, 4.2, 5.0, 2.4])
    assert r.factor == pytest.approx(1000.0)
    assert r.status == "doan"
    assert r.assumed is True


def test_insunits_0_khong_co_so_do_dung_pham_vi_nhu_cu():
    r = resolve_units(0, 16.0, [])
    assert r.factor == pytest.approx(1000.0)
    assert r.status == "doan"


# ---------------------------------------------------------------- qua bộ đọc DXF thật
def _doc_can_ho_inch_sai():
    """Căn hộ 5 m x 4 m vẽ bằng mm nhưng khai báo inch, có nhãn phòng, kích thước và khung A3 1/100."""
    doc = ezdxf.new("R2013", setup=True)
    doc.units = 1  # INSUNITS = inch (khai báo sai)
    msp = doc.modelspace()
    h = 100
    for xa, ya, xb, yb in [
        (-h, -h, 5000 + h, h), (5000 - h, -h, 5000 + h, 4000 + h),
        (-h, 4000 - h, 5000 + h, 4000 + h), (-h, -h, h, 4000 + h),
    ]:
        msp.add_lwpolyline([(xa, ya), (xb, ya), (xb, yb), (xa, yb)], close=True,
                           dxfattribs={"layer": "I-A-WALL-FULL"})
    msp.add_text("Phòng khách", dxfattribs={"height": 200}).set_placement((2500, 2000))
    msp.add_linear_dim(base=(0, -800), p1=(0, 0), p2=(5000, 0)).render()
    msp.add_linear_dim(base=(-800, 0), p1=(0, 0), p2=(0, 4000), angle=90).render()
    msp.add_lwpolyline([(-5000, -5000), (37000, -5000), (37000, 24700), (-5000, 24700)], close=True,
                       dxfattribs={"layer": "I-A-ANNO-TTBLK"})
    TMP_DIR.mkdir(exist_ok=True)
    path = TMP_DIR / "can-ho-inch-sai.dxf"
    doc.saveas(str(path))
    return path


def test_doc_dxf_khai_bao_inch_sai_duoc_sua_ve_mm_va_canh_bao():
    result = analyze_dxf(_doc_can_ho_inch_sai())
    assert result["scale"]["mm_per_px"] == pytest.approx(1.0)
    assert result["scale"]["assumed"] is True
    codes = {w["code"] for w in result["warnings"]}
    assert "units_corrected" in codes
    room = result["plan"]["floors"][0]["rooms"][0]
    assert room["name"] == "Phòng khách"
    # Tường dày 200 mm quanh hộp 5000 x 4000 (tâm tường): thông thủy 4,8 x 3,8 m, không phải 25,4^2 lần.
    assert room["area_m2"] == pytest.approx(4.8 * 3.8, rel=0.02)
    assert room["needs_confirmation"] is True
    dims = result["plan"]["floors"][0]["dimensions"]
    assert any(d["value_mm"] == pytest.approx(5000, abs=1) for d in dims)
    assert all(d["value_mm"] < 100_000 for d in dims)


def test_canh_bao_don_vi_sua_lai_noi_ro_don_vi_khai_bao_va_don_vi_da_dung():
    warning = next(w for w in analyze_dxf(_doc_can_ho_inch_sai())["warnings"] if w["code"] == "units_corrected")
    assert "inch" in warning["message"]
    assert "milimét" in warning["message"]
