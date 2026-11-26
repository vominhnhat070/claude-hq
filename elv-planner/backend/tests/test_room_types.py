"""Phân loại loại phòng từ tên tiếng Việt, có dấu hoặc không dấu."""

from __future__ import annotations

import pytest

from app.analysis.room_types import classify_room_name, is_area_label, is_room_label


@pytest.mark.parametrize(
    "name, expected",
    [
        ("Phòng ngủ 1", "phong_ngu"),
        ("Phong ngu 2", "phong_ngu"),
        ("PN1 - ngủ master", "phong_ngu"),
        ("WC", "wc"),
        ("Nhà vệ sinh", "wc"),
        ("Toilet", "wc"),
        ("Phòng thay đồ", "phong_thay_do"),
        ("Phong thay do", "phong_thay_do"),
        ("Bếp", "bep"),
        ("Phòng khách", "phong_khach"),
        ("Kho", "kho"),
        ("Kho hàng", "kho"),
        ("Thu ngân", "thu_ngan"),
        ("Khu trưng bày 1", "trung_bay"),
        ("Hành lang", "hanh_lang"),
        ("Phòng họp", "phong_hop"),
        ("Văn phòng 1", "van_phong"),
        ("Van phong 3", "van_phong"),
        ("Phòng kỹ thuật", "ky_thuat"),
        ("Cầu thang", "cau_thang"),
        ("Cổng và sân trước", "cong_san"),
        ("Phòng lạ lùng", "khac"),
        ("SẢNH", "hanh_lang"),
        ("SẢNH THANG", "hanh_lang"),
        ("HÀNH LAN", "hanh_lang"),
        ("LỄ TÂN + BG SR", "thu_ngan"),
        ("P. TƯ VẤN VIP", "van_phong"),
        ("PHÒNG LÀM VIỆC", "van_phong"),
        ("PHÒNG GIÁM ĐỐC", "van_phong"),
        ("PHÒNG ĐÀO TẠO", "phong_hop"),
    ],
)
def test_phan_loai_theo_tu_khoa(name, expected):
    assert classify_room_name(name) == expected


def test_nhan_phong_la_nhan_co_tu_khoa():
    assert is_room_label("Phòng ngủ 1") is True
    assert is_room_label("Kho") is True
    for text in ("SẢNH", "LỄ TÂN + BG SR", "P. TƯ VẤN VIP", "HÀNH LAN"):
        assert is_room_label(text) is True, text


@pytest.mark.parametrize("text", ["16,0 m²", "10400", "RACK", "LÊN", "TẦNG 1 - cao độ 0 mm", ""])
def test_nhan_khong_phai_phong(text):
    assert is_room_label(text) is False


def test_nhan_dien_nhan_dien_tich():
    assert is_area_label("16,0 m²") is True
    assert is_area_label("72 m2") is True
    assert is_area_label("Phòng ngủ 1") is False
