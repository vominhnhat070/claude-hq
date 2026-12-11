"""Ghép toàn bộ tính toán cáp (cabling/service.py) trên hai mẫu và tình huống vượt 90 m."""

from __future__ import annotations

import copy

import pytest

from app.design.proposal import build_proposal
from app.cabling import service as S
from tests.design_fixtures import device, floor, form, plan_of, rect_room
from tests.helpers import FORM_INPUTS, load_sample_plan


def _design(plan, devices, form_inputs=None):
    return {
        "schema_version": "1.0",
        "plan_ref": plan["project"]["id"],
        "form_inputs": copy.deepcopy(form_inputs or FORM_INPUTS),
        "devices": devices,
        "cable_runs": [],
        "bins": [],
    }


def _sample_design(name):
    plan = load_sample_plan(name)
    proposal = build_proposal(plan, copy.deepcopy(FORM_INPUTS))
    return plan, _design(plan, proposal["devices"])


def test_mau_nha_o_moi_tuyen_co_ket_qua_va_khong_vuot_90_m_thieu_canh_bao():
    plan, design = _sample_design("nha-o-1-tang.plan.json")
    out = S.compute_cabling(plan, design, FORM_INPUTS)
    non_rack = [d for d in design["devices"] if d["type"] != "rack"]
    assert len(out["runs"]) == len(non_rack)
    assert out["summary"]["runs"] == len(non_rack)
    assert out["summary"]["limit_m"] == 90
    for run in out["runs"]:
        assert run["total_m"] > 0
        assert run["color"] in ("camera", "wifi")
        assert len(run["polyline"]) >= 2
        if run["total_m"] > 90:
            assert run["tia"]["status"] == "error"
        else:
            assert run["tia"]["status"] in ("ok", "warning")
    assert out["tia"]["ok"] == (not out["tia"]["errors"])
    assert out["bins"] and sum(len(b["runs"]) for b in out["bins"]) == len(out["runs"])
    assert out["bom"]["nvr"]["channels_per_unit"] >= out["summary"]["cameras"]
    assert any("chưa kiểm tra" in a for a in out["assumptions"]) or any(
        "chưa kiểm tra" in w["message"] for w in out["warnings"])


def test_mau_showroom_hai_tang_co_tuyen_qua_truc_dung():
    plan, design = _sample_design("showroom-2-tang.plan.json")
    out = S.compute_cabling(plan, design, FORM_INPUTS)
    f2_devices = [d for d in design["devices"] if d["floor_id"] == "F2" and d["type"] != "rack"]
    if f2_devices:
        assert any(len(set(r["polyline_floors"])) > 1 for r in out["runs"])
    for run in out["runs"]:
        assert run["total_m"] > 0
        assert set(run["polyline_floors"]) <= {"F1", "F2"}


def test_tuyen_dai_hon_90_m_bao_do_va_bao_tia():
    # Kho rack ở đầu, phòng khách ở cuối hành lang dài 196 m: tuyến ~197 m ngang.
    rooms = [
        rect_room("KHO", "Kho", "kho", 0, 0, 4000, 4000),
        rect_room("HL", "Hành lang", "hanh_lang", 4000, 0, 196000, 4000),
        rect_room("PK", "Phòng khách", "phong_khach", 196000, 0, 200000, 4000),
    ]
    plan = plan_of([floor("F1", "Tầng 1", 0, rooms, [])])
    devices = [
        device("RACK-01", "rack", "F1", 1000, 1000, room_id="KHO"),
        device("CAM-D01", "camera_dome", "F1", 198000, 1000, room_id="PK"),
    ]
    out = S.compute_cabling(plan, _design(plan, devices), FORM_INPUTS)
    run = out["runs"][0]
    assert run["total_m"] > 190
    assert run["tia"]["status"] == "error"
    assert "90" in run["tia"]["message"]
    assert out["tia"]["ok"] is False
    assert out["tia"]["longest"]["run_id"] == run["id"]
    assert out["tia"]["longest"]["limit_m"] == 90
    assert any(e["ref"] == run["id"] for e in out["tia"]["errors"])


def test_chua_co_thiet_bi_bao_409():
    plan = load_sample_plan("nha-o-1-tang.plan.json")
    with pytest.raises(S.CablingError) as exc:
        S.compute_cabling(plan, _design(plan, []), FORM_INPUTS)
    assert "thiết bị" in str(exc.value).lower()


def test_chua_co_rack_bao_409():
    plan = load_sample_plan("nha-o-1-tang.plan.json")
    devices = [device("CAM-D01", "camera_dome", "F1", 1000, 1000, room_id="R-KHO")]
    with pytest.raises(S.CablingError) as exc:
        S.compute_cabling(plan, _design(plan, devices), FORM_INPUTS)
    assert "rack" in str(exc.value).lower()


def test_sua_tay_tinh_lai_tong_va_tia():
    plan, design = _sample_design("nha-o-1-tang.plan.json")
    base = S.compute_cabling(plan, design, FORM_INPUTS)
    run = base["runs"][0]
    out = S.compute_cabling(plan, design, FORM_INPUTS,
                            overrides={run["id"]: {"horizontal_mm": 100000}})
    changed = next(r for r in out["runs"] if r["id"] == run["id"])
    assert changed["horizontal_mm"] == 100000
    assert changed["total_m"] == pytest.approx(run["total_m"] - run["horizontal_mm"] / 1000 * 1.1 + 100 * 1.1,
                                               abs=0.2)
    assert changed["manual_fields"] == ["horizontal_mm"]


def test_sua_tay_tuyen_khong_ton_tai_bao_loi():
    plan, design = _sample_design("nha-o-1-tang.plan.json")
    with pytest.raises(S.OverrideError):
        S.compute_cabling(plan, design, FORM_INPUTS, overrides={"KHONG-CO": {"horizontal_mm": 1}})


def test_gia_tri_sua_tay_am_bi_loi():
    plan, design = _sample_design("nha-o-1-tang.plan.json")
    run_id = S.compute_cabling(plan, design, FORM_INPUTS)["runs"][0]["id"]
    with pytest.raises(S.OverrideError):
        S.compute_cabling(plan, design, FORM_INPUTS, overrides={run_id: {"slack_mm": -1}})


def test_sua_tay_duoc_giu_khi_tinh_lai_tu_thiet_ke_da_luu():
    plan, design = _sample_design("nha-o-1-tang.plan.json")
    first = S.compute_cabling(plan, design, FORM_INPUTS)
    run_id = first["runs"][0]["id"]
    saved = S.compute_cabling(plan, design, FORM_INPUTS, overrides={run_id: {"vertical_mm": 2500}})
    design2 = dict(design, cable_runs=saved["runs"])
    again = S.compute_cabling(plan, design2, FORM_INPUTS)
    assert next(r for r in again["runs"] if r["id"] == run_id)["vertical_mm"] == 2500


def test_du_lieu_dau_vao_form_co_chieu_cao_tran_uu_tien_form():
    plan, design = _sample_design("nha-o-1-tang.plan.json")
    form_inputs = form(ceiling_height_mm=3600)
    out = S.compute_cabling(plan, _design(plan, design["devices"], form_inputs), form_inputs)
    assert any("3600" in a for a in out["assumptions"])


def _hai_tang_khong_truc(dx2: float = 42000.0, rack_floor: str = "F2"):
    """Hai tầng giống nhau, tầng 2 vẽ lệch dx2, KHÔNG có trục đứng hay cầu thang. Camera ở tầng 1, rack ở tầng rack_floor."""
    def level(fid, elev, dx):
        rooms = [rect_room(f"R-{fid}", "Phòng", "kho", dx, 0, dx + 8000, 6000)]
        from tests.design_fixtures import rect_walls
        return floor(fid, fid, elev, rooms, rect_walls(f"W{fid}", dx, 0, dx + 8000, 6000))
    plan = plan_of([level("F1", 0, 0), level("F2", 3600, dx2)])
    rack_x = {"F1": 1000, "F2": dx2 + 1000}[rack_floor]
    devices = [device("RACK-01", "rack", rack_floor, rack_x, 1000, room_id=f"R-{rack_floor}"),
               device("CAM-D01", "camera_dome", "F1", 6000, 4000, room_id="R-F1"),
               device("AP-01", "ap", "F2", dx2 + 5000, 3000, room_id="R-F2")]
    return plan, _design(plan, devices)


def test_thieu_truc_dung_gia_dinh_truc_cho_tang_khac_rack_va_canh_bao():
    plan, design = _hai_tang_khong_truc()
    out = S.compute_cabling(plan, design, None)
    runs = {r["device_id"]: r for r in out["runs"]}
    assert all(r["tia_status"] != "khong_co_duong" for r in runs.values())
    assert runs["CAM-D01"]["vertical_mm"] > 3000.0  # có đoạn dây đứng giữa hai tầng
    warn = [w for w in out["warnings"] if w["code"] == "gia_dinh_truc_dung"]
    assert len(warn) == 1 and warn[0]["ref"] == "F1"
    assert any("giả định trục đứng" in a for a in out["assumptions"])
    assert not any(f.get("risers") for f in plan["floors"])  # không sửa mặt bằng gốc


def test_rack_o_tang_mot_camera_tang_hai_cung_duoc_gia_dinh_truc():
    plan, design = _hai_tang_khong_truc(rack_floor="F1")
    out = S.compute_cabling(plan, design, None)
    assert all(r["tia_status"] != "khong_co_duong" for r in out["runs"])
    assert [w["ref"] for w in out["warnings"] if w["code"] == "gia_dinh_truc_dung"] == ["F2"]


def test_da_co_truc_dung_thi_khong_gia_dinh_them():
    plan, design = _sample_design("showroom-2-tang.plan.json")
    out = S.compute_cabling(plan, design, None)
    assert not [w for w in out["warnings"] if w["code"] == "gia_dinh_truc_dung"]


def test_thiet_bi_ngoai_phong_bao_ly_do_cu_the():
    plan, design = _hai_tang_khong_truc()
    design["devices"][1]["x"], design["devices"][1]["y"] = 99999.0, 99999.0  # camera F1 ngoài mọi phòng
    out = S.compute_cabling(plan, design, None)
    run = next(r for r in out["runs"] if r["device_id"] == "CAM-D01")
    assert run["tia_status"] == "khong_co_duong"
    assert "ngoài mọi phòng" in run["tia"]["message"] and "CAM-D01" in run["tia"]["message"]
