"""Kiểm tra mặt bằng, thiết kế, biểu mẫu theo JSON Schema."""

from __future__ import annotations

import copy

import pytest

from app.errors import AppError
from app.validation import validate_design, validate_form_inputs, validate_plan
from tests.helpers import FORM_INPUTS, csrf, load_sample_plan, login_as, minimal_design


def test_mau_nha_o_va_showroom_hop_le():
    validate_plan(load_sample_plan("nha-o-1-tang.plan.json"))
    validate_plan(load_sample_plan("showroom-2-tang.plan.json"))


def test_thiet_ke_toi_thieu_hop_le():
    validate_design(minimal_design())


def test_schema_version_sai_bi_tu_choi_bang_tieng_viet():
    plan = load_sample_plan()
    plan["schema_version"] = "2.0"

    with pytest.raises(AppError) as info:
        validate_plan(plan)

    assert info.value.status_code == 422
    assert "schema_version" in info.value.message
    assert "không" in info.value.message


def test_thieu_truong_bat_buoc_neu_ro_ten_truong():
    plan = load_sample_plan()
    del plan["floors"]

    with pytest.raises(AppError) as info:
        validate_plan(plan)

    assert "thiếu trường 'floors'" in info.value.message


def test_loai_phong_khong_nam_trong_danh_sach():
    plan = load_sample_plan()
    plan["floors"][0]["rooms"] = [
        {
            "id": "R1",
            "name": "Phòng lạ",
            "type": "khong_co",
            "polygon": [[0, 0], [1000, 0], [1000, 1000]],
            "area_m2": 0.5,
            "confidence": 1,
            "needs_confirmation": False,
        }
    ]

    with pytest.raises(AppError) as info:
        validate_plan(plan)

    assert "floors.0.rooms.0.type" in info.value.message


def test_truong_la_bi_tu_choi():
    plan = load_sample_plan()
    plan["project"]["ten_la"] = "x"

    with pytest.raises(AppError):
        validate_plan(plan)


def test_bieu_mau_sai_loai_cong_trinh():
    form = copy.deepcopy(FORM_INPUTS)
    form["building_type"]["value"] = "lau_dai"

    with pytest.raises(AppError) as info:
        validate_form_inputs(form)

    assert info.value.status_code == 422


def test_bieu_mau_day_du_hop_le():
    validate_form_inputs(copy.deepcopy(FORM_INPUTS))


def test_thiet_ke_thieu_bins_bi_tu_choi():
    design = minimal_design()
    del design["bins"]

    with pytest.raises(AppError):
        validate_design(design)


def test_api_tu_choi_mat_bang_sai_va_khong_luu(client):
    login_as(client, "validate_user")
    created = client.post("/api/projects", json={"name": "Kiểm tra"}, headers=csrf(client))
    project_id = created.json()["id"]
    bad_plan = load_sample_plan()
    bad_plan["schema_version"] = "9.9"

    response = client.put(
        f"/api/projects/{project_id}", json={"plan": bad_plan}, headers=csrf(client)
    )

    assert response.status_code == 422
    after = client.get(f"/api/projects/{project_id}").json()
    assert after["current_version"] == 1
