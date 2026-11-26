"""Ràng buộc cứng và kiểm tra thiết bị (validate_devices).

Camera KHÔNG BAO GIỜ được đặt trong phòng ngủ, WC hoặc phòng thay đồ. Kiểm tra theo hình học: điểm nằm
trong đa giác phòng cấm (kể cả trên biên) là vi phạm, dù room_id ghi phòng khác.
"""

from __future__ import annotations

import pytest

from app.design.proposal import validate_devices
from tests.design_fixtures import device, floor, plan_of, rect_room, rect_walls
from tests.helpers import load_sample_plan

NHA_O = load_sample_plan("nha-o-1-tang.plan.json")
SHOWROOM = load_sample_plan("showroom-2-tang.plan.json")

RACK = device("RACK-01", "rack", "F1", 1000, 9000, room_id="R-PK")


def _codes(result, key="errors") -> set[str]:
    return {item["code"] for item in result[key]}


def _synthetic_plan() -> dict:
    """Tầng 1: phòng ngủ, hành lang, WC, phòng thay đồ, kho. Tầng 2: phòng ngủ và WC."""
    f1_rooms = [
        rect_room("PN1", "Phòng ngủ 1", "phong_ngu", 0, 0, 4000, 4000),
        rect_room("HL", "Hành lang", "hanh_lang", 4000, 0, 6000, 8000),
        rect_room("WC", "WC", "wc", 6000, 0, 8000, 3000),
        rect_room("TT", "Phòng thay đồ", "phong_thay_do", 0, 4000, 4000, 8000),
        rect_room("KHO", "Kho", "kho", 6000, 3000, 8000, 8000),
    ]
    f1_walls = rect_walls("F1-O", 0, 0, 8000, 8000) + rect_walls("F1-I", 4000, 0, 4000, 4000, thickness=100)
    f2_rooms = [
        rect_room("PN2", "Phòng ngủ 2", "phong_ngu", 0, 0, 4000, 4000),
        rect_room("WC2", "WC tầng 2", "wc", 4000, 0, 6000, 3000),
    ]
    f2_walls = rect_walls("F2-O", 0, 0, 6000, 4000)
    return plan_of([
        floor("F1", "Tầng 1", 0, f1_rooms, f1_walls),
        floor("F2", "Tầng 2", 3000, f2_rooms, f2_walls),
    ], plan_id="PT-SYN")


# ---- Ràng buộc cứng: phòng cấm ----

def test_camera_trong_wc_bi_chan_du_room_id_dung():
    result = validate_devices(NHA_O, [device("CAM-D01", "camera_dome", "F1", 6000, 8000, room_id="R-WC")])
    assert "phong_cam_cam" in _codes(result)
    assert [e["device_id"] for e in result["errors"] if e["code"] == "phong_cam_cam"] == ["CAM-D01"]


def test_room_id_ghi_phong_khac_van_bi_chan_theo_hinh_hoc():
    # Điểm (6000, 8000) nằm trong WC (R-WC), nhưng người dùng gắn nhầm là kho R-KHO.
    result = validate_devices(NHA_O, [device("CAM-D01", "camera_dome", "F1", 6000, 8000, room_id="R-KHO")])
    assert "phong_cam_cam" in _codes(result)


def test_room_id_bo_trong_van_bi_chan_theo_hinh_hoc():
    result = validate_devices(NHA_O, [device("CAM-B01", "camera_body", "F1", 6000, 8000, room_id=None)])
    assert "phong_cam_cam" in _codes(result)


def test_camera_trong_phong_thay_do_bi_chan():
    plan = _synthetic_plan()
    result = validate_devices(plan, [device("CAM-D01", "camera_dome", "F1", 2000, 6000, room_id="TT")])
    assert "phong_cam_cam" in _codes(result)


def test_camera_trong_phong_ngu_tang_2_bi_chan():
    plan = _synthetic_plan()
    result = validate_devices(plan, [device("CAM-D01", "camera_dome", "F2", 2000, 2000, room_id=None)])
    assert "phong_cam_cam" in _codes(result)
    assert all(e["device_id"] == "CAM-D01" for e in result["errors"] if e["code"] == "phong_cam_cam")


def test_camera_trong_wc_tang_2_bi_chan_khi_ghi_nham_phong():
    plan = _synthetic_plan()
    result = validate_devices(plan, [device("CAM-B01", "camera_body", "F2", 5000, 1500, room_id="PN2")])
    assert "phong_cam_cam" in _codes(result)


def test_showroom_wc_tang_2_bi_chan():
    result = validate_devices(SHOWROOM, [device("CAM-D01", "camera_dome", "F2", 2000, 10500, room_id="T2-WC")])
    assert "phong_cam_cam" in _codes(result)


def test_diem_tren_bien_phong_cam_bi_chan():
    # (0, 2000) nằm trên tường ngoài, cũng là biên của phòng ngủ 1.
    result = validate_devices(NHA_O, [device("CAM-D01", "camera_dome", "F1", 0, 2000, room_id=None)])
    assert "phong_cam_cam" in _codes(result)


def test_diem_ngoai_bien_1mm_khong_bi_coi_la_phong_cam():
    result = validate_devices(NHA_O, [device("CAM-D01", "camera_dome", "F1", -1, 2000, room_id=None)])
    assert "phong_cam_cam" not in _codes(result)


def test_ap_trong_phong_ngu_khong_bi_chan_boi_quy_tac_camera():
    plan = _synthetic_plan()
    result = validate_devices(plan, [device("AP-01", "ap", "F2", 2000, 2000, room_id="PN2")])
    assert "phong_cam_cam" not in _codes(result)


def test_camera_trong_hanh_lang_hop_le():
    result = validate_devices(NHA_O, [device("CAM-B01", "camera_body", "F1", 4600, 2000, room_id="R-HL"), RACK])
    assert result["errors"] == []


# ---- Ràng buộc cứng: tường, mặt bằng, tầng ----

def test_camera_tren_tuong_bi_chan():
    result = validate_devices(NHA_O, [device("CAM-B01", "camera_body", "F1", 4000, 2000, room_id="R-HL")])
    assert "tren_tuong" in _codes(result)


def test_camera_ngoai_mat_bang_bi_chan():
    result = validate_devices(NHA_O, [device("CAM-D01", "camera_dome", "F1", 50000, 50000, room_id=None)])
    assert "ngoai_mat_bang" in _codes(result)


def test_thiet_bi_o_tang_khong_ton_tai_bi_chan():
    result = validate_devices(NHA_O, [device("CAM-D01", "camera_dome", "F9", 4600, 2000, room_id="R-HL")])
    assert "tang_khong_co" in _codes(result)


def test_room_id_khong_co_tren_tang_la_canh_bao():
    result = validate_devices(NHA_O, [device("CAM-D01", "camera_dome", "F1", 4600, 2000, room_id="R-XYZ"), RACK])
    assert "phong_khong_ton_tai" in _codes(result, "warnings")


# ---- Cảnh báo và dữ liệu sai ----

def test_hai_thiet_bi_cung_loai_gan_nhau_bi_canh_bao_trung_vi_tri():
    devices = [
        device("CAM-D01", "camera_dome", "F1", 4600, 2000, room_id="R-HL"),
        device("CAM-D02", "camera_dome", "F1", 4700, 2100, room_id="R-HL"),
        RACK,
    ]
    result = validate_devices(NHA_O, devices)
    assert result["errors"] == []
    assert "trung_vi_tri" in _codes(result, "warnings")


def test_thieu_rack_la_canh_bao():
    result = validate_devices(NHA_O, [device("CAM-D01", "camera_dome", "F1", 4600, 2000, room_id="R-HL")])
    assert "thieu_rack" in _codes(result, "warnings")


def test_danh_sach_rong_khong_canh_bao_thieu_rack():
    assert validate_devices(NHA_O, []) == {"errors": [], "warnings": []}


def test_ma_thiet_bi_trung_bi_loi():
    devices = [device("CAM-D01", "camera_dome", "F1", 4600, 2000, room_id="R-HL"),
               device("CAM-D01", "camera_body", "F1", 4600, 5000, room_id="R-HL"), RACK]
    assert "trung_ma" in _codes(validate_devices(NHA_O, devices))


def test_thieu_truong_toa_do_bi_loi_du_lieu_sai():
    bad = device("CAM-D01", "camera_dome", "F1", 4600, 2000, room_id="R-HL")
    del bad["x"]
    result = validate_devices(NHA_O, [bad, RACK])
    assert "du_lieu_sai" in _codes(result)


def test_loai_thiet_bi_la_bi_loi_du_lieu_sai():
    bad = device("ABC-1", "drone", "F1", 4600, 2000, room_id="R-HL")
    assert "du_lieu_sai" in _codes(validate_devices(NHA_O, [bad, RACK]))


@pytest.mark.parametrize("x", [4600, 4601])
def test_ket_qua_validate_chi_phu_thuoc_du_lieu_dau_vao(x):
    first = validate_devices(NHA_O, [device("CAM-B01", "camera_body", "F1", x, 2000, room_id="R-HL"), RACK])
    second = validate_devices(NHA_O, [device("CAM-B01", "camera_body", "F1", x, 2000, room_id="R-HL"), RACK])
    assert first == second
