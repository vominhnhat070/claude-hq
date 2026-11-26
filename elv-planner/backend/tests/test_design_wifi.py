"""Wifi: phủ đủ ngưỡng, trần AP, khoảng cách tối thiểu, ưu tiên hành lang cho phòng ngủ, tất định.

Kiểm tra trên hai mẫu (nhà ở 1 tầng, showroom 2 tầng) và trên một mặt bằng tổng hợp có phòng ngủ sau tường.
"""

from __future__ import annotations

import json
import math

import pytest

from app.design.context import floors_of
from app.design.proposal import build_proposal
from app.design.wifi import indoor_coverage_percent
from app.validation import RULES
from tests.design_fixtures import floor, form, plan_of, rect_room, rect_walls
from tests.helpers import load_sample_plan

NHA_O = load_sample_plan("nha-o-1-tang.plan.json")
SHOWROOM = load_sample_plan("showroom-2-tang.plan.json")
TARGET = float(RULES["wifi"]["coverage_target_pct"]["value"])
CAP = int(RULES["wifi"]["max_ap_per_floor"]["value"])
MIN_GAP_MM = float(RULES["wifi"]["min_ap_gap_m"]["value"]) * 1000.0
EXTRA_PREFIX = "Bổ sung"
CLOSED = set(RULES["wifi"]["closed_room_types"]["value"])


@pytest.fixture(scope="module")
def nha_o():
    return build_proposal(NHA_O, form())


@pytest.fixture(scope="module")
def showroom():
    return build_proposal(SHOWROOM, form())


def _aps(result, floor_id=None):
    return [d for d in result["devices"] if d["type"] == "ap" and (floor_id is None or d["floor_id"] == floor_id)]


def _floor(plan, floor_id):
    return next(f for f in floors_of(plan) if f.id == floor_id)


def _is_extra(ap) -> bool:
    return ap["reason"].startswith(EXTRA_PREFIX)


# ---- Phủ đủ ngưỡng ----

def test_nha_o_phu_du_nguong(nha_o):
    floor1 = _floor(NHA_O, "F1")
    percent = indoor_coverage_percent(floor1, _aps(nha_o, "F1"))
    assert percent >= TARGET, percent
    assert not any(w["code"] == "wifi_chua_phu" for w in nha_o["warnings"]), nha_o["warnings"]


def test_showroom_moi_tang_phu_du_nguong(showroom):
    for fl in floors_of(SHOWROOM):
        percent = indoor_coverage_percent(fl, _aps(showroom, fl.id))
        assert percent >= TARGET, (fl.id, percent)


# ---- Trần số AP, khoảng cách, không trùng vị trí ----

def test_ap_bo_sung_khong_day_tong_so_ap_vuot_tran(nha_o, showroom):
    for result, plan in ((nha_o, NHA_O), (showroom, SHOWROOM)):
        for fl in floors_of(plan):
            on_floor = _aps(result, fl.id)
            if any(_is_extra(a) for a in on_floor):
                assert len(on_floor) <= CAP, (fl.id, len(on_floor))


def test_ap_bo_sung_cach_moi_ap_khac_it_nhat_nguong(nha_o, showroom):
    for result in (nha_o, showroom):
        for ap in (a for a in _aps(result) if _is_extra(a)):
            others = [o for o in _aps(result, ap["floor_id"]) if o is not ap]
            for other in others:
                dist = math.hypot(ap["x"] - other["x"], ap["y"] - other["y"])
                assert dist >= MIN_GAP_MM, (ap, other, dist)


def test_khong_hai_ap_trung_vi_tri(nha_o, showroom):
    for result in (nha_o, showroom):
        positions = [(a["floor_id"], a["x"], a["y"]) for a in _aps(result)]
        assert len(positions) == len(set(positions))


# ---- Phòng kín và lý do ----

def test_phong_kin_van_mot_ap_va_khong_them_ap_vao_phong_kin(showroom):
    for fl in floors_of(SHOWROOM):
        closed = [r for r in fl.rooms if r["type"] in CLOSED]
        for room in closed:
            aps = [a for a in _aps(showroom, fl.id) if a["room_id"] == room["id"]]
            assert len(aps) == 1, (room["id"], aps)
            assert not _is_extra(aps[0]), aps[0]


def test_ap_bo_sung_co_ly_do_ro_rang(nha_o, showroom):
    extras = [a for r in (nha_o, showroom) for a in _aps(r) if _is_extra(a)]
    for ap in extras:
        assert "để phủ phòng" in ap["reason"], ap["reason"]
        assert "tường làm giảm tín hiệu" in ap["reason"], ap["reason"]


# ---- Tất định ----

def test_ket_qua_tat_dinh(nha_o):
    again = build_proposal(NHA_O, form())
    assert json.dumps(again["devices"], sort_keys=True) == json.dumps(nha_o["devices"], sort_keys=True)


# ---- Ưu tiên phòng ngủ từ hành lang ----

def _bedroom_plan():
    """Phòng khách rộng, hành lang ở một đầu, phòng ngủ sau bức tường gạch (cách phòng khách 2 bức tường).

    Vị trí AP nền ở phòng khách cách xa hành lang đủ để ứng viên hành lang còn hợp lệ theo khoảng cách tối thiểu.
    """
    rooms = [
        rect_room("R-PK", "Phòng khách", "phong_khach", 0, 0, 12000, 5000),
        rect_room("R-HL", "Hành lang", "hanh_lang", 0, 5000, 2000, 8000),
        rect_room("R-PN", "Phòng ngủ", "phong_ngu", 0, 8000, 4000, 11000),
    ]
    walls = (
        rect_walls("W-PK", 0, 0, 12000, 5000)
        + rect_walls("W-HL", 0, 5000, 2000, 8000)
        + rect_walls("W-PN", 0, 8000, 4000, 11000)
    )
    return plan_of([floor("F1", "Tầng 1", 0, rooms, walls)])


def test_phong_ngu_thieu_song_duoc_them_ap_o_hanh_lang():
    """Khi còn điểm phòng ngủ chưa phủ và có ứng viên hợp lệ ở hành lang, AP bổ sung đặt ở hành lang."""
    plan = _bedroom_plan()
    result = build_proposal(plan, form(wifi_users=5))
    extras_for_bedroom = [a for a in _aps(result) if _is_extra(a) and "Phòng ngủ" in a["reason"]]
    assert extras_for_bedroom, result["devices"]
    for ap in extras_for_bedroom:
        assert ap["room_id"] == "R-HL", ap
        assert ap["reason"].startswith("Bổ sung để phủ phòng Phòng ngủ vì tường làm giảm tín hiệu."), ap


def _closed_ids(fl) -> set[str]:
    return {r["id"] for r in fl.rooms if r["type"] in CLOSED}
