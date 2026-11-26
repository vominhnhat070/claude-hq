"""Hình học cho bố trí thiết bị: đa giác, điểm trong đa giác, khoảng cách, tường, quạt FOV, đường nhìn.

Đơn vị: mm. Hướng: độ, 0 = trục +y (Bắc), tăng theo chiều kim đồng hồ (cùng quy ước north_deg).
"""

from __future__ import annotations

import math

import pytest

from app.design import geometry as g

SQUARE_4M = [(0, 0), (4000, 0), (4000, 4000), (0, 4000)]
L_SHAPE = [(0, 0), (6000, 0), (6000, 2000), (2000, 2000), (2000, 6000), (0, 6000)]


def wall(p1, p2, thickness=200, material="gach"):
    return {"p1": list(p1), "p2": list(p2), "thickness_mm": thickness, "material": material}


def test_dien_tich_hinh_vuong_4m_la_16m2():
    assert g.area_m2(SQUARE_4M) == pytest.approx(16.0)


def test_dien_tich_hinh_chu_L():
    assert g.area_m2(L_SHAPE) == pytest.approx((6000 * 2000 + 2000 * 4000) / 1e6)


def test_tam_hinh_vuong_nam_giua():
    assert g.centroid(SQUARE_4M) == pytest.approx((2000.0, 2000.0))


def test_diem_trong_da_giac_va_ngoai_da_giac():
    assert g.point_in_polygon((2000, 2000), SQUARE_4M)
    assert not g.point_in_polygon((4500, 2000), SQUARE_4M)
    assert not g.point_in_polygon((-1, -1), SQUARE_4M)


def test_diem_tren_canh_duoc_tinh_la_trong_khi_boundary_true():
    assert g.point_in_polygon((4000, 2000), SQUARE_4M, boundary=True)
    assert not g.point_in_polygon((4000, 2000), SQUARE_4M, boundary=False)


def test_diem_trong_hinh_chu_L_o_nhanh_loi_bi_loai():
    assert g.point_in_polygon((1000, 5000), L_SHAPE)
    assert not g.point_in_polygon((4000, 4000), L_SHAPE)


def test_khoang_cach_diem_den_doan_vuong_goc_va_dau_mut():
    assert g.dist_point_segment((500, 300), (0, 0), (1000, 0)) == pytest.approx(300.0)
    assert g.dist_point_segment((1500, 0), (0, 0), (1000, 0)) == pytest.approx(500.0)
    assert g.dist_point_segment((3, 4), (0, 0), (0, 0)) == pytest.approx(5.0)


def test_khoang_cach_den_bien_da_giac():
    assert g.dist_to_boundary((2000, 2000), SQUARE_4M) == pytest.approx(2000.0)
    assert g.dist_to_boundary((100, 2000), SQUARE_4M) == pytest.approx(100.0)


def test_doan_thang_cat_nhau_va_song_song():
    assert g.segments_intersect((0, 0), (10, 10), (0, 10), (10, 0))
    assert not g.segments_intersect((0, 0), (10, 0), (0, 1), (10, 1))
    assert not g.segments_intersect((0, 0), (1, 0), (2, 0), (3, 0))


def test_huong_theo_quy_uoc_bac_la_0_va_chieu_kim_dong_ho():
    assert g.heading((0, 0), (0, 5)) == pytest.approx(0.0)
    assert g.heading((0, 0), (5, 0)) == pytest.approx(90.0)
    assert g.heading((0, 0), (0, -5)) == pytest.approx(180.0)
    assert g.heading((0, 0), (-5, 0)) == pytest.approx(270.0)


def test_chenh_goc_nho_nhat_qua_moc_360():
    assert g.angle_diff(350, 10) == pytest.approx(20.0)
    assert g.angle_diff(10, 350) == pytest.approx(20.0)
    assert g.angle_diff(0, 180) == pytest.approx(180.0)


def test_tuong_chan_duong_nhin_khi_tuong_nam_giua():
    walls = [wall((-1000, 1000), (1000, 1000))]
    assert g.wall_crossings((0, 0), (0, 2000), walls)
    assert not g.wall_crossings((0, 0), (0, 500), walls)


def test_duong_nhin_khong_bi_chan_khi_tuong_nam_ngoai_doan():
    walls = [wall((5000, 0), (5000, 4000))]
    assert g.wall_crossings((0, 0), (4000, 0), walls) == []


def test_diem_trong_quat_fov_trong_goc_va_tam():
    # Camera hướng Bắc (0 độ), FOV 100 độ, tầm 6 m: nửa góc 50 độ.
    assert g.in_sector((0, 0), 0, 100, 6000, (0, 3000))
    assert g.in_sector((0, 0), 0, 100, 6000, (2000, 2000))        # 45 độ: trong quạt
    assert not g.in_sector((0, 0), 0, 100, 6000, (3000, 0))       # 90 độ: ngoài quạt
    assert not g.in_sector((0, 0), 0, 100, 6000, (0, 7000))       # quá tầm


def test_quat_bi_tuong_chan_khong_tinh_la_nhin_thay():
    walls = [wall((-2000, 1500), (2000, 1500))]
    assert not g.camera_sees((0, 0), 0, 100, 6000, (0, 3000), walls)
    assert g.camera_sees((0, 0), 0, 100, 6000, (0, 1000), walls)


def test_phan_tram_phu_chi_tinh_muc_tieu_trong_quat_va_khong_bi_tuong_chan():
    targets = [(0, 500), (0, 1000), (0, 3000), (0, 5000)]
    cameras = [{"apex": (0, 0), "dir_deg": 0, "fov_deg": 100, "range_mm": 4000}]
    walls = [wall((-2000, 2000), (2000, 2000))]
    # 500, 1000 và 3000 nằm trong quạt, nhưng 3000 bị tường ở 2000 chắn.
    assert g.coverage_percent(targets, cameras, walls) == pytest.approx(50.0)
    assert g.coverage_percent(targets, cameras, []) == pytest.approx(75.0)


def test_phan_tram_phu_khi_khong_co_muc_tieu_la_100():
    assert g.coverage_percent([], [], []) == 100.0


def test_da_giac_quat_co_dinh_va_nam_gon_trong_tam():
    poly = g.view_polygon((0, 0), 0, 100, 6000, [], steps=20)
    assert poly[0] == (0.0, 0.0)
    assert len(poly) == 22
    for x, y in poly[1:]:
        assert math.hypot(x, y) <= 6000 + 1e-6


def test_da_giac_quat_bi_tuong_cat_ngan_lai():
    walls = [wall((-2000, 1500), (2000, 1500))]
    poly = g.view_polygon((0, 0), 0, 100, 6000, walls, steps=40)
    far = [p for p in poly[1:] if p[1] > 1600]
    assert far == []


def test_luoi_diem_trong_da_giac_chi_lay_diem_ben_trong():
    points = g.grid_points(SQUARE_4M, 1000)
    assert all(g.point_in_polygon(p, SQUARE_4M) for p in points)
    assert len(points) == 9  # 1000, 2000, 3000 theo mỗi trục (không lấy đường biên)


def test_diem_trong_sau_nhat_cach_tuong_it_nhat():
    point = g.interior_point(SQUARE_4M)
    assert point == pytest.approx((2000.0, 2000.0), abs=1.0)


def test_diem_trong_cua_hinh_chu_L_nam_trong_da_giac():
    point = g.interior_point(L_SHAPE)
    assert g.point_in_polygon(point, L_SHAPE)
    assert g.dist_to_boundary(point, L_SHAPE) > 900


def test_khoang_cach_toi_tuong_tru_nua_be_day():
    walls = [wall((0, 0), (4000, 0), thickness=200)]
    assert g.wall_clearance((2000, 500), walls) == pytest.approx(400.0)
    assert g.wall_clearance((2000, 100), walls) == pytest.approx(0.0)


def test_tuong_khong_co_thi_khoang_cach_vo_cuc():
    assert g.wall_clearance((0, 0), []) == math.inf
