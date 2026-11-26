"""Kiểm thử thuật toán tính toán: quy đổi đơn vị INSUNITS, đoán đơn vị, loại ngoại lai, tỉ lệ pixel->mm.

Viết trước khi có mã triển khai (TDD).
"""

from __future__ import annotations

import pytest

from app.analysis.units import (
    DEFAULT_MM_PER_PX,
    guess_factor_from_extent,
    insunits_factor,
    reject_outliers,
    scale_from_pairs,
)


@pytest.mark.parametrize(
    "code, factor",
    [(1, 25.4), (2, 304.8), (4, 1.0), (5, 10.0), (6, 1000.0)],
)
def test_insunits_quy_doi_dung(code, factor):
    assert insunits_factor(code) == pytest.approx(factor)


@pytest.mark.parametrize("code", [0, 3, 99, None])
def test_insunits_khong_xac_dinh_tra_none(code):
    assert insunits_factor(code) is None


def test_doan_don_vi_tu_kich_thuoc_mm():
    # Bản vẽ 16 000 đơn vị, coi là mm -> nhà 16 m. Ưu tiên mm.
    factor, method = guess_factor_from_extent(16000)
    assert factor == 1.0
    assert method == "theo_kich_thuoc"


def test_doan_don_vi_tu_kich_thuoc_met():
    # Bản vẽ 16 đơn vị, coi là m -> 16 000 mm.
    factor, method = guess_factor_from_extent(16)
    assert factor == 1000.0
    assert method == "theo_kich_thuoc"


def test_doan_don_vi_tu_kich_thuoc_cm():
    # 1600 đơn vị là cm -> 16 m; nhưng coi là mm thì 1.6 m cũng hợp lệ. Mặc định mm nếu cả hai đều hợp lý?
    # Quy tắc: thứ tự ưu tiên mm, cm, m; 1600 mm = 1.6 m nằm ngoài [2000, 80000] nên chọn cm.
    factor, method = guess_factor_from_extent(1600)
    assert factor == 10.0
    assert method == "theo_kich_thuoc"


def test_doan_don_vi_khong_khop_ve_mm_mac_dinh():
    factor, method = guess_factor_from_extent(1.6)
    assert factor == 1.0
    assert method == "mac_dinh_mm"


def test_doan_don_vi_kich_thuoc_bang_khong():
    factor, method = guess_factor_from_extent(0)
    assert factor == 1.0
    assert method == "mac_dinh_mm"


def test_loai_ngoai_lai_bang_mad():
    kept, rejected = reject_outliers([100, 101, 99, 100, 102, 250])
    assert 250 not in kept
    assert rejected == 1
    assert len(kept) == 5


def test_loai_ngoai_lai_khi_cac_gia_tri_bang_nhau():
    kept, rejected = reject_outliers([10, 10, 10, 12])
    # MAD bằng 0 -> giữ các giá trị bằng trung vị, loại giá trị khác trung vị.
    assert kept == [10, 10, 10]
    assert rejected == 1


def test_loai_ngoai_lai_danh_sach_rong():
    assert reject_outliers([]) == ([], 0)


def test_loai_ngoai_lai_it_mau_khong_loai():
    kept, rejected = reject_outliers([10, 50])
    assert kept == [10, 50]
    assert rejected == 0


def test_ti_le_pixel_theo_trung_vi():
    # Hai số đo 4000 mm dài 400 px và 401 px, một số đo 8000 mm dài 800 px. Tỉ lệ ~10 mm/px.
    result = scale_from_pairs([(4000, 400), (4000, 401), (8000, 800), (4000, 399)])
    assert result is not None
    assert result.mm_per_px == pytest.approx(10.0, rel=0.01)
    assert result.samples == 4
    assert result.assumed is False
    assert result.needs_confirmation is False


def test_ti_le_loai_bo_so_do_sai():
    # Một số đo ghi sai (4000 mm nhưng chỉ dài 40 px) bị loại, tỉ lệ vẫn ~10.
    pairs = [(4000, 400), (4000, 402), (4000, 398), (4000, 401), (4000, 40)]
    result = scale_from_pairs(pairs)
    assert result is not None
    assert result.mm_per_px == pytest.approx(10.0, rel=0.02)
    assert result.rejected == 1
    assert result.samples == 4


def test_ti_le_bo_qua_doan_khong_hop_le():
    # Khoảng cách px bằng 0 hoặc âm bị bỏ qua, không gây chia cho 0.
    result = scale_from_pairs([(4000, 0), (4000, -5), (4000, 400), (4000, 400)])
    assert result is not None
    assert result.samples == 2
    assert result.mm_per_px == pytest.approx(10.0)


def test_ti_le_khong_co_so_do_tra_none():
    assert scale_from_pairs([]) is None
    assert scale_from_pairs([(0, 0), (-1, 10)]) is None


def test_ti_le_mot_so_do_van_co_gia_tri_nhung_can_xac_nhan():
    result = scale_from_pairs([(4000, 400)])
    assert result is not None
    assert result.mm_per_px == pytest.approx(10.0)
    assert result.samples == 1
    assert result.needs_confirmation is True


def test_ti_le_do_phan_tan_duoc_ghi_lai():
    tight = scale_from_pairs([(4000, 400), (4000, 400), (4000, 401), (4000, 399)])
    loose = scale_from_pairs([(4000, 400), (4000, 300), (4000, 500), (4000, 420)])
    assert tight is not None and loose is not None
    assert loose.spread > tight.spread
    assert tight.spread >= 0


def test_mac_dinh_gia_dinh_khi_khong_co_so_do():
    assert DEFAULT_MM_PER_PX > 0
