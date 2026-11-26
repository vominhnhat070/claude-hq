"""Công thức chiều dài tuyến cáp (cabling/lengths.py). Số kiểm tra tính tay, ghi phép tính trong từng test.

ngang = tổng polyline (mm). lên/xuống = trần->thiết bị + (trần - cao rack) + chênh cao tầng.
dự phòng = 3000 (rack) + 500 (thiết bị). TỔNG = (ngang + lên/xuống + dự phòng) x 1,10, làm tròn lên 0,1 m.
"""

from __future__ import annotations

import pytest

from app.cabling import lengths as L


def test_polyline_length_cong_vuong_goc():
    # (0,0)->(1000,0): 1000; (1000,0)->(1000,2000): 2000. Tổng 3000 mm.
    assert L.polyline_length_mm([(0, 0), (1000, 0), (1000, 2000)]) == pytest.approx(3000)


def test_polyline_mot_diem_hoac_rong_bang_0():
    assert L.polyline_length_mm([]) == 0.0
    assert L.polyline_length_mm([(5, 5)]) == 0.0


def test_vi_du_tay_20m_dome_tran_3m_rack_1_8m():
    # ngang 20000. lên/xuống: 300 + (3000-1800)=1200 -> 1500. dự phòng 3000+500=3500.
    # pre = 20000 + 1500 + 3500 = 25000. TỔNG = 25000 x 1,1 = 27500 mm = 27,5 m.
    out = L.run_lengths(horizontal_mm=20000, device_type="camera_dome", ceiling_mm=3000, rack_height_mm=1800)
    assert out["horizontal_mm"] == 20000
    assert out["vertical_mm"] == 1500
    assert out["slack_mm"] == 3500
    assert out["total_mm"] == pytest.approx(27500)
    assert out["total_m"] == 27.5


def test_camera_than_lon_hon_dome_0_6m():
    # lên/xuống: 600 + 1200 = 1800. pre = 20000+1800+3500 = 25300. x1,1 = 27830 mm -> 27,9 m.
    out = L.run_lengths(20000, "camera_body", 3000, 1800)
    assert out["vertical_mm"] == 1800
    assert out["total_m"] == 27.9


def test_chenh_cao_tang_cong_vao_doan_dung():
    # ngang 10000, dome, trần 3000, rack 1800, chênh tầng 3600:
    # lên/xuống = 300 + 1200 + 3600 = 5100. pre = 10000+5100+3500 = 18600. x1,1 = 20460 -> 20,5 m.
    out = L.run_lengths(10000, "camera_dome", 3000, 1800, elevation_mm=3600)
    assert out["vertical_mm"] == 5100
    assert out["total_m"] == 20.5


def test_rack_cao_hon_tran_khong_cho_chieu_am():
    # rack 3200 > trần 3000: phần (trần - rack) bị kẹp về 0, chỉ còn drop 300 của AP.
    out = L.run_lengths(1000, "ap", 3000, 3200)
    assert out["vertical_mm"] == 300


def test_hao_hut_ap_len_tong_khong_len_tung_thanh_phan():
    # 1000 + 300 + 1200 + 3500 = 6000 -> x1,1 = 6600 mm = 6,6 m.
    out = L.run_lengths(1000, "ap", 3000, 1800)
    assert out["total_mm"] == pytest.approx(6600)
    assert out["total_m"] == 6.6


def test_lam_tron_len_0_1_m():
    # pre = 1001+300+1200+3500 = 6001. x1,1 = 6601,1 mm -> 66,011 (0,1 m) -> 67 -> 6,7 m.
    out = L.run_lengths(1001, "ap", 3000, 1800)
    assert out["total_m"] == 6.7


def test_tong_lai_tu_ba_thanh_phan_khi_sua_tay():
    total_mm, total_m = L.recompute_total(horizontal_mm=20000, vertical_mm=1500, slack_mm=3500, waste_pct=10)
    assert total_mm == pytest.approx(27500)
    assert total_m == 27.5


def test_loai_thiet_bi_la_bi_loi():
    with pytest.raises(ValueError):
        L.drop_mm("khong_co")


def test_hang_so_lay_tu_rules():
    assert L.RACK_SLACK_MM == 3000
    assert L.DEVICE_SLACK_MM == 500
    assert L.WASTE_PCT == 10
