"""API cabling: POST /api/projects/{id}/cabling (tính, không ghi) và lưu qua PUT design.

Hợp đồng: xem DATA.md mục 12. Không dùng AI, không tốn lượt.
"""

from __future__ import annotations

import copy

from tests.helpers import FORM_INPUTS, csrf, load_sample_plan, login, make_user

NHA_O = load_sample_plan("nha-o-1-tang.plan.json")
PW = "Mat-khau-kiem-thu-2026"


def _login(client, username="cabling"):
    make_user(username)
    assert login(client, username).status_code == 200


def _project(client, plan=None):
    pid = client.post("/api/projects", json={"name": "Dự án cáp", "building_type": "nha_o"},
                      headers=csrf(client)).json()["id"]
    if plan is not None:
        response = client.put(f"/api/projects/{pid}", json={"plan": plan, "form_inputs": copy.deepcopy(FORM_INPUTS)},
                              headers=csrf(client))
        assert response.status_code == 200, response.text
    return pid


def _post(client, pid, body=None):
    return client.post(f"/api/projects/{pid}/cabling", json=body or {}, headers=csrf(client))


def _save_proposal(client, pid, plan):
    proposal = client.post(f"/api/projects/{pid}/proposal", json={}, headers=csrf(client))
    assert proposal.status_code == 200, proposal.text
    design = {
        "schema_version": "1.0",
        "plan_ref": plan["project"]["id"],
        "form_inputs": copy.deepcopy(FORM_INPUTS),
        "devices": proposal.json()["devices"],
        "cable_runs": [],
        "bins": [],
    }
    response = client.put(f"/api/projects/{pid}", json={"design": design}, headers=csrf(client))
    assert response.status_code == 200, response.text
    return design


def test_chua_co_thiet_ke_tra_409_tieng_viet(client):
    _login(client)
    pid = _project(client, NHA_O)
    response = _post(client, pid)
    assert response.status_code == 409, response.text
    assert "thiết bị" in response.json()["detail"].lower()


def test_tinh_cap_sau_khi_luu_thiet_bi(client):
    _login(client)
    pid = _project(client, NHA_O)
    _save_proposal(client, pid, NHA_O)
    response = _post(client, pid)
    assert response.status_code == 200, response.text
    body = response.json()
    for key in ("runs", "bins", "bom", "tia", "summary", "warnings", "assumptions"):
        assert key in body, key
    assert body["summary"]["limit_m"] == 90
    assert body["runs"] and body["runs"][0]["color"] in ("camera", "wifi")


def test_post_khong_ghi_gi_vao_du_an(client):
    _login(client)
    pid = _project(client, NHA_O)
    _save_proposal(client, pid, NHA_O)
    _post(client, pid)
    detail = client.get(f"/api/projects/{pid}").json()
    assert detail.get("design") is None or not detail["design"].get("cable_runs")


def test_luu_ket_qua_bang_put_design_va_doc_lai(client):
    _login(client)
    pid = _project(client, NHA_O)
    design = _save_proposal(client, pid, NHA_O)
    result = _post(client, pid).json()
    design = dict(design, cable_runs=result["runs"], bins=result["bins"], bom=result["bom"])
    response = client.put(f"/api/projects/{pid}", json={"design": design}, headers=csrf(client))
    assert response.status_code == 200, response.text
    stored = client.get(f"/api/projects/{pid}").json()
    assert stored["design"]["cable_runs"]


def test_sua_tay_tuyen_khong_ton_tai_tra_422(client):
    _login(client)
    pid = _project(client, NHA_O)
    _save_proposal(client, pid, NHA_O)
    response = _post(client, pid, {"overrides": {"KHONG-CO": {"horizontal_mm": 100}}})
    assert response.status_code == 422, response.text


def test_sua_tay_am_hoac_la_bi_chan(client):
    _login(client)
    pid = _project(client, NHA_O)
    _save_proposal(client, pid, NHA_O)
    response = _post(client, pid, {"overrides": {"RUN-CAM-D01": {"horizontal_mm": -5}}})
    assert response.status_code == 422, response.text


def test_truong_la_bi_tu_choi(client):
    _login(client)
    pid = _project(client, NHA_O)
    _save_proposal(client, pid, NHA_O)
    response = _post(client, pid, {"ai": True})
    assert response.status_code == 422, response.text


def test_du_an_khac_chu_khong_thay(client):
    _login(client)
    pid = _project(client, NHA_O)
    _save_proposal(client, pid, NHA_O)
    make_user("nguoi-khac")
    client.post("/api/auth/logout", headers=csrf(client))
    login(client, "nguoi-khac")
    assert _post(client, pid).status_code == 404
