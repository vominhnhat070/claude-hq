"""Đề xuất phương án: camera, wifi, rack, hợp đồng dữ liệu, tất định.

Kiểm tra trên hai mẫu (nhà ở 1 tầng, showroom 2 tầng) và trên mặt bằng tổng hợp để kiểm tra từng quy tắc.
"""

from __future__ import annotations

import math

import pytest

from app.design import geometry as g
from app.design.context import Floor, floors_of
from app.design.proposal import NoPlanError, build_proposal, validate_devices
from app.design.rack import route_length_mm
from app.design.wifi import effective_radius_mm
from app.validation import validate_design
from tests.design_fixtures import floor, form, plan_of, rect_room, rect_walls
from tests.helpers import load_sample_plan

NHA_O = load_sample_plan("nha-o-1-tang.plan.json")
SHOWROOM = load_sample_plan("showroom-2-tang.plan.json")
GATE_FORM = {"outdoor_observe_areas": [{"name": "Cổng chính", "room_id": "R-SAN"}]}


def _proposal(plan, **overrides) -> dict:
    return build_proposal(plan, form(**overrides))


def _cams(result):
    return [d for d in result["devices"] if d["type"] in ("camera_dome", "camera_body")]


def _rooms_with(result, room_id, dev_type=None):
    return [d for d in result["devices"] if d["room_id"] == room_id and (dev_type is None or d["type"] == dev_type)]


def _floor_of(plan, fid) -> Floor:
    return next(f for f in floors_of(plan) if f.id == fid)


# ---- Camera: vị trí theo quy tắc ----

def test_nha_o_khong_co_camera_trong_phong_ngu_va_wc():
    result = _proposal(NHA_O, outdoor_observe_areas=GATE_FORM["outdoor_observe_areas"])
    floor1 = _floor_of(NHA_O, "F1")
    for cam in _cams(result):
        assert cam["room_id"] not in ("R-PN1", "R-PN2", "R-WC"), cam
        assert floor1.forbidden_at((cam["x"], cam["y"])) is None, cam


def test_nha_o_co_camera_cua_chinh_khach_bep_hanh_lang_cong():
    result = _proposal(NHA_O, outdoor_observe_areas=GATE_FORM["outdoor_observe_areas"])
    door = (4700, 0)
    hallway = _rooms_with(result, "R-HL")
    assert any(math.hypot(d["x"] - door[0], d["y"] - door[1]) <= 3000 for d in hallway), hallway
    assert _rooms_with(result, "R-PK", "camera_dome")
    assert _rooms_with(result, "R-BEP", "camera_dome")
    assert _rooms_with(result, "R-HL", "camera_body")
    assert _rooms_with(result, "R-SAN", "camera_body")


def test_showroom_camera_o_khu_tai_san_va_loi_ra():
    result = _proposal(SHOWROOM)
    for room_id in ("T1-TN", "T1-KN", "T1-KH", "T1-TB1", "T1-TB2", "T1-TB3"):
        assert _rooms_with(result, room_id, "camera_body"), room_id
    # Lối ra chính F1-O01 (7000, 0) nằm trong khu trưng bày 1.
    assert any(math.hypot(d["x"] - 7000, d["y"]) <= 3000 for d in _rooms_with(result, "T1-TB1"))


def test_showroom_khong_co_camera_trong_wc_hai_tang():
    result = _proposal(SHOWROOM)
    assert not _rooms_with(result, "T1-WC")
    assert not _rooms_with(result, "T2-WC")


def test_camera_dome_o_goc_quay_cheo_vao_tam_phong():
    plan = plan_of([floor("F1", "Tầng 1", 0,
                          [rect_room("PK", "Phòng khách", "phong_khach", 0, 0, 4000, 4000)],
                          rect_walls("W", 0, 0, 4000, 4000))])
    domes = _rooms_with(_proposal(plan), "PK", "camera_dome")
    assert domes
    for dome in domes:
        off = dome["direction_deg"] % 90
        assert abs(off - 45) <= 1.0, dome


def test_fov_camera_dome_va_than_theo_rules():
    result = _proposal(NHA_O)
    dome = _rooms_with(result, "R-PK", "camera_dome")[0]
    assert dome["fov"] == {"angle_deg": 100, "range_mm": 6000, "dir_deg": pytest.approx(dome["direction_deg"], abs=0.01)}
    body = _rooms_with(result, "R-HL", "camera_body")[0]
    assert body["fov"]["angle_deg"] == 90
    assert body["fov"]["range_mm"] == 30000


def test_muc_an_ninh_cao_co_nhieu_camera_hon_thap():
    low = _cams(_proposal(NHA_O, security_level="thap"))
    high = _cams(_proposal(NHA_O, security_level="cao"))
    assert len(high) > len(low)


def test_muc_an_ninh_cao_moi_cua_co_it_nhat_hai_camera():
    result = _proposal(SHOWROOM, security_level="cao")
    door_cams = [d for d in _cams(result) if d["room_id"] == "T1-TB1"]
    assert len(door_cams) >= 2


def test_cung_dau_vao_cho_cung_ket_qua():
    first = _proposal(SHOWROOM, security_level="cao")
    second = _proposal(SHOWROOM, security_level="cao")
    assert first == second


def test_ma_thiet_bi_theo_mau_va_duy_nhat():
    result = _proposal(SHOWROOM)
    codes = [d["code"] for d in result["devices"]]
    assert len(codes) == len(set(codes))
    for d in result["devices"]:
        if d["type"] == "camera_dome":
            assert d["code"].startswith("CAM-D")
        elif d["type"] == "camera_body":
            assert d["code"].startswith("CAM-B")
        elif d["type"] == "ap":
            assert d["code"].startswith("AP-")
        elif d["type"] == "rack":
            assert d["code"] == "RACK-01"


# ---- Hợp đồng và ràng buộc của phương án ----

def test_phuong_an_khop_hop_dong_api():
    result = _proposal(NHA_O, outdoor_observe_areas=GATE_FORM["outdoor_observe_areas"])
    assert set(result) >= {"devices", "rack", "summary", "warnings", "assumptions"}
    for d in result["devices"]:
        assert set(d) >= {"id", "code", "type", "floor_id", "room_id", "room_name", "x", "y",
                          "direction_deg", "reason", "locked", "assumed"}
        assert d["locked"] is False
        assert d["assumed"] is True
        assert d["reason"].strip()
    assert result["summary"]["cameras"] == len(_cams(result))
    assert result["summary"]["aps"] == sum(1 for d in result["devices"] if d["type"] == "ap")
    assert set(result["summary"]["by_type"]) == {"camera_dome", "camera_body", "ap", "rack"}
    assert result["rack"]["device_id"] == next(d["id"] for d in result["devices"] if d["type"] == "rack")


@pytest.mark.parametrize("plan_name", ["nha-o-1-tang.plan.json", "showroom-2-tang.plan.json"])
def test_phuong_an_mau_khong_vi_pham_rang_buoc_cung(plan_name):
    plan = load_sample_plan(plan_name)
    result = _proposal(plan, outdoor_observe_areas=GATE_FORM["outdoor_observe_areas"])
    check = validate_devices(plan, result["devices"])
    assert check["errors"] == []


@pytest.mark.parametrize("plan_name", ["nha-o-1-tang.plan.json", "showroom-2-tang.plan.json"])
def test_phuong_an_mau_dung_schema_thiet_ke(plan_name):
    plan = load_sample_plan(plan_name)
    result = _proposal(plan)
    design = {
        "schema_version": "1.0",
        "plan_ref": plan["project"]["id"],
        "form_inputs": form(),
        "devices": result["devices"],
        "cable_runs": [],
        "bins": [],
    }
    validate_design(design)


def test_moi_ap_nam_cach_tuong_du_xa():
    result = _proposal(SHOWROOM)
    for ap in (d for d in result["devices"] if d["type"] == "ap"):
        floor_ = _floor_of(SHOWROOM, ap["floor_id"])
        assert floor_.wall_gap((ap["x"], ap["y"])) >= 150, ap


def test_moi_ap_cach_chi_mot_ap_chung_nam_trong_phong():
    result = _proposal(SHOWROOM)
    for room_id in ("T2-VP1", "T2-VP2", "T2-VP3", "T2-PH"):
        aps = _rooms_with(result, room_id, "ap")
        assert len(aps) == 1, (room_id, aps)


def test_nguoi_dung_nhap_so_nguoi_tang_so_ap():
    few = _proposal(NHA_O, wifi_users=20)
    many = _proposal(NHA_O, wifi_users=100)
    ap_few = sum(1 for d in few["devices"] if d["type"] == "ap")
    ap_many = sum(1 for d in many["devices"] if d["type"] == "ap")
    # 100 người cho sàn 4 AP theo quy tắc người dùng. Bước phủ sóng có thể đã đạt ngưỡng ở 20 người,
    # khi đó số AP bằng nhau: số AP không được giảm khi tăng số người.
    assert ap_many >= 4
    assert ap_many >= ap_few


def test_thieu_so_nguoi_thi_gia_dinh_theo_dien_tich_va_ghi_assumed():
    result = build_proposal(NHA_O, {**form(), "wifi_users": {"value": None, "assumed": True}})
    assert any("người dùng" in a and "giả định" in a for a in result["assumptions"]), result["assumptions"]


def test_khong_co_mat_bang_thi_bao_loi():
    empty = plan_of([floor("F1", "Tầng 1", 0, [], [])])
    with pytest.raises(NoPlanError):
        build_proposal(empty, None)


def test_bieu_mau_trong_van_dung_mac_dinh_va_ghi_gia_dinh():
    result = build_proposal(NHA_O, None)
    assert result["devices"]
    assert any("an ninh" in a for a in result["assumptions"])


def test_rack_phong_nguoi_dung_chi_dinh():
    result = _proposal(NHA_O, rack_location={"floor_id": "F1", "room_id": "R-PK", "position_mm": None})
    rack = next(d for d in result["devices"] if d["type"] == "rack")
    assert rack["room_id"] == "R-PK"
    assert "Người dùng" in result["rack"]["reason"]


def test_rack_nha_o_dat_trong_kho():
    result = _proposal(NHA_O)
    rack = next(d for d in result["devices"] if d["type"] == "rack")
    assert rack["room_id"] == "R-KHO"
    assert rack["floor_id"] == "F1"


def test_rack_showroom_mac_dinh_tang_thap_nhat_va_thuoc_khu_uu_tien():
    result = _proposal(SHOWROOM)
    rack = next(d for d in result["devices"] if d["type"] == "rack")
    assert rack["floor_id"] == "F1"
    assert rack["room_id"] in ("T1-KN", "T1-KT", "T1-CT", "T1-KH")
    assert "tầng" in result["rack"]["reason"].lower()


def test_rack_chon_vi_tri_tong_day_nho_nhat_trong_ung_vien():
    floors = floors_of(SHOWROOM)
    result = _proposal(SHOWROOM)
    rack = next(d for d in result["devices"] if d["type"] == "rack")
    devices = [d for d in result["devices"] if d["type"] != "rack"]

    def total(x, y, fid):
        return sum(route_length_mm(fid, (x, y), d["floor_id"], (d["x"], d["y"]), floors) for d in devices)

    best = total(rack["x"], rack["y"], rack["floor_id"])
    room = _floor_of(SHOWROOM, "F1").room("T1-KN")
    cx, cy = g.centroid(room["polygon"])
    assert best <= total(cx, cy, "F1") + 1e-6


def test_day_ket_noi_qua_truc_dung_khi_co_truc():
    floors = floors_of(SHOWROOM)
    # Cáp giữa hai tầng phải đi qua trục TD-01 (3200, 8000) nếu có. Đường qua trục không bao giờ ngắn hơn.
    # Trục TD-01 có tâm (3600, 8400). Điểm (2000, 10500) trên tầng 2: qua trục = 10000 + 3700 + 3600 (chênh cao) = 17300.
    via_riser = route_length_mm("F1", (1000, 1000), "F2", (2000, 10500), floors)
    no_riser = route_length_mm("F1", (1000, 1000), "F2", (2000, 10500), [
        Floor(id=f.id, name=f.name, elevation_mm=f.elevation_mm, rooms=f.rooms, walls=f.walls) for f in floors
    ])
    assert via_riser == pytest.approx(17300.0)
    assert no_riser == pytest.approx(14100.0)
    assert via_riser >= no_riser


def test_wifi_xuyen_tuong_gach_giam_ban_kinh():
    walls = [{"p1": [-5000, 3000], "p2": [5000, 3000], "thickness_mm": 200, "material": "gach"}]
    radius = effective_radius_mm((0, 0), (0, 6000), walls, 8000)
    assert radius == pytest.approx(8000 * 10 ** (-10 / 35), rel=1e-6)
    assert effective_radius_mm((0, 0), (0, 2000), walls, 8000) == pytest.approx(8000)


def test_wifi_be_tong_suy_hao_nhieu_hon_gach():
    gach = [{"p1": [-5000, 3000], "p2": [5000, 3000], "thickness_mm": 200, "material": "gach"}]
    be_tong = [{"p1": [-5000, 3000], "p2": [5000, 3000], "thickness_mm": 200, "material": "be_tong"}]
    assert effective_radius_mm((0, 0), (0, 6000), be_tong, 8000) < effective_radius_mm((0, 0), (0, 6000), gach, 8000)


def test_nha_o_co_ap_bo_sung_de_phu_day_du_va_canh_bao_khop_nguong():
    """Nhà ở 95 m² khu mở: quy tắc diện tích cho 1 AP, nhưng suy hao tường làm vài phòng chưa phủ nên phải thêm AP.
    Cảnh báo wifi_chua_phu chỉ xuất hiện khi vẫn còn vùng chưa phủ trên ngưỡng cảnh báo."""
    from app.design.wifi import indoor_coverage_percent
    from app.validation import RULES

    result = _proposal(NHA_O)
    aps = [d for d in result["devices"] if d["type"] == "ap"]
    percent = indoor_coverage_percent(_floor_of(NHA_O, "F1"), aps)
    warn_pct = float(RULES["wifi"]["uncovered_warn_pct"]["value"])
    has_warning = any(w["code"] == "wifi_chua_phu" for w in result["warnings"])
    assert 0.0 <= percent <= 100.0
    assert has_warning == (100.0 - percent > warn_pct), (percent, result["warnings"])
    assert len(aps) > 1, aps


def test_tia_vuot_90m_bao_canh_bao():
    from app.design.proposal import tia_warnings

    floors = floors_of(SHOWROOM)
    far = {"id": "CAM-B99", "type": "camera_body", "floor_id": "F1", "x": 92000, "y": 500, "room_id": "T1-KN"}
    rack = {"id": "RACK-01", "type": "rack", "floor_id": "F1", "x": 500, "y": 500, "room_id": "T1-KN"}
    result = tia_warnings([far], rack, floors)
    assert [w["ref"] for w in result] == ["CAM-B99"]
    assert result[0]["code"] == "vuot_90m"


def test_mat_bang_tong_hop_hanh_lang_co_camera_than_va_phu_cao():
    plan = plan_of([floor("F1", "Tầng 1", 0, [
        rect_room("KHO", "Kho", "kho", 0, 0, 3000, 3000),
        rect_room("HL", "Hành lang", "hanh_lang", 3000, 0, 15000, 3000),
    ], rect_walls("W", 0, 0, 15000, 3000))])
    result = _proposal(plan)
    corridor = _rooms_with(result, "HL", "camera_body")
    assert corridor
    assert not [w for w in result["warnings"] if w["code"] == "hanh_lang_phu_thap"]
