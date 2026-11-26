"""API đề xuất và ràng buộc khi lưu thiết kế: POST proposal, POST proposal/validate, PUT design.

Hợp đồng (không đổi): xem DATA.md mục API đề xuất.
"""

from __future__ import annotations

import copy

from tests.helpers import FORM_INPUTS, csrf, load_sample_plan, login, make_user

NHA_O = load_sample_plan("nha-o-1-tang.plan.json")
SHOWROOM = load_sample_plan("showroom-2-tang.plan.json")
PW = "Mat-khau-kiem-thu-2026"


def _project(client, plan=None, form=True) -> int:
    response = client.post("/api/projects", json={"name": "Dự án đề xuất", "building_type": "nha_o"},
                           headers=csrf(client))
    assert response.status_code == 201, response.text
    pid = response.json()["id"]
    if plan is not None:
        body = {"plan": plan}
        if form:
            body["form_inputs"] = copy.deepcopy(FORM_INPUTS)
        response = client.put(f"/api/projects/{pid}", json=body, headers=csrf(client))
        assert response.status_code == 200, response.text
    return pid


def _login(client, username="ngoc"):
    make_user(username)
    assert login(client, username).status_code == 200


def _propose(client, pid):
    return client.post(f"/api/projects/{pid}/proposal", json={}, headers=csrf(client))


def _design_from(plan, devices):
    return {
        "schema_version": "1.0",
        "plan_ref": plan["project"]["id"],
        "form_inputs": copy.deepcopy(FORM_INPUTS),
        "devices": devices,
        "cable_runs": [],
        "bins": [],
    }


def test_de_xuat_khi_chua_co_mat_bang_tra_409_tieng_viet(client):
    _login(client)
    pid = _project(client)

    response = _propose(client, pid)

    assert response.status_code == 409, response.text
    assert response.json()["detail"] == "Chưa có mặt bằng để đề xuất. Hãy nhập hoặc phân tích bản vẽ trước."


def test_de_xuat_tra_phuong_an_theo_mat_bang_va_bieu_mau_da_luu(client):
    _login(client)
    pid = _project(client, NHA_O)

    response = _propose(client, pid)

    assert response.status_code == 200, response.text
    body = response.json()
    assert {"devices", "rack", "summary", "warnings", "assumptions"} <= set(body)
    assert body["summary"]["cameras"] >= 4
    assert body["summary"]["aps"] >= 1
    assert all(d["room_name"] != "Phòng ngủ 1" for d in body["devices"] if d["type"].startswith("camera"))


def test_de_xuat_tat_dinh_qua_api(client):
    _login(client)
    pid = _project(client, SHOWROOM)
    first = _propose(client, pid).json()
    second = _propose(client, pid).json()
    assert first == second


def test_de_xuat_co_truong_la_bi_tu_choi_422(client):
    _login(client)
    pid = _project(client, NHA_O)
    response = client.post(f"/api/projects/{pid}/proposal", json={"ten": "x"}, headers=csrf(client))
    assert response.status_code == 422


def test_de_xuat_cua_nguoi_khac_tra_404(client):
    _login(client, "chu")
    pid = _project(client, NHA_O)
    client.cookies.clear()
    _login(client, "nguoi-la")
    assert _propose(client, pid).status_code == 404


def test_validate_bao_loi_camera_trong_wc(client):
    _login(client)
    pid = _project(client, NHA_O)
    devices = [{"id": "CAM-D01", "code": "CAM-D01", "type": "camera_dome", "floor_id": "F1", "room_id": "R-WC",
                "x": 6000, "y": 8000, "direction_deg": 0, "reason": "thử", "locked": False, "assumed": True}]

    response = client.post(f"/api/projects/{pid}/proposal/validate", json={"devices": devices},
                           headers=csrf(client))

    assert response.status_code == 200, response.text
    body = response.json()
    assert [e["code"] for e in body["errors"]] == ["phong_cam_cam"]
    assert body["errors"][0]["device_id"] == "CAM-D01"


def test_validate_phuong_an_de_xuat_khong_co_loi(client):
    _login(client)
    pid = _project(client, NHA_O)
    devices = _propose(client, pid).json()["devices"]

    response = client.post(f"/api/projects/{pid}/proposal/validate", json={"devices": devices},
                           headers=csrf(client))

    assert response.status_code == 200
    assert response.json()["errors"] == []


def test_validate_tu_choi_truong_la(client):
    _login(client)
    pid = _project(client, NHA_O)
    response = client.post(f"/api/projects/{pid}/proposal/validate", json={"devices": [], "x": 1},
                           headers=csrf(client))
    assert response.status_code == 422


def test_luu_thiet_ke_co_camera_trong_wc_bi_tu_choi_422(client):
    _login(client)
    pid = _project(client, NHA_O)
    devices = [{"id": "CAM-D01", "code": "CAM-D01", "type": "camera_dome", "floor_id": "F1", "room_id": "R-WC",
                "x": 6000, "y": 8000, "direction_deg": 0, "reason": "thử", "locked": False, "assumed": True}]

    response = client.put(f"/api/projects/{pid}", json={"design": _design_from(NHA_O, devices)},
                          headers=csrf(client))

    assert response.status_code == 422, response.text
    assert "Camera 'CAM-D01'" in response.json()["detail"]
    assert "phòng ngủ, WC" in response.json()["detail"]


def test_luu_thiet_ke_camera_trong_phong_ngu_bi_tu_choi_du_ghi_nham_phong(client):
    _login(client)
    pid = _project(client, NHA_O)
    devices = [{"id": "CAM-D01", "code": "CAM-D01", "type": "camera_dome", "floor_id": "F1", "room_id": "R-KHO",
                "x": 2000, "y": 2000, "direction_deg": 0, "reason": "thử", "locked": False, "assumed": True}]

    response = client.put(f"/api/projects/{pid}", json={"design": _design_from(NHA_O, devices)},
                          headers=csrf(client))

    assert response.status_code == 422


def test_luu_thiet_ke_theo_phuong_an_duoc_chap_nhan(client):
    _login(client)
    pid = _project(client, NHA_O)
    devices = _propose(client, pid).json()["devices"]

    response = client.put(f"/api/projects/{pid}", json={"design": _design_from(NHA_O, devices)},
                          headers=csrf(client))

    assert response.status_code == 200, response.text
    saved = client.get(f"/api/projects/{pid}", headers=csrf(client)).json()
    assert len(saved["design"]["devices"]) == len(devices)


def test_luu_thiet_ke_camera_ngoai_mat_bang_bi_tu_choi(client):
    _login(client)
    pid = _project(client, NHA_O)
    devices = [{"id": "CAM-D01", "code": "CAM-D01", "type": "camera_dome", "floor_id": "F1", "room_id": None,
                "x": 90000, "y": 90000, "direction_deg": 0, "reason": "thử", "locked": False, "assumed": True}]
    response = client.put(f"/api/projects/{pid}", json={"design": _design_from(NHA_O, devices)},
                          headers=csrf(client))
    assert response.status_code == 422
    assert "ngoài mặt bằng" in response.json()["detail"]


def test_ma_loi_validate_la_chuoi_co_dinh(client):
    """Các mã lỗi trả về là chuỗi cố định: người dùng và giao diện dựa vào đó."""
    from app.design.proposal import validate_devices

    result = validate_devices(NHA_O, [{"id": "X", "type": "ap", "floor_id": "F1", "x": 1e9, "y": 0}])
    assert {e["code"] for e in result["errors"]} <= {"ngoai_mat_bang", "tren_tuong", "du_lieu_sai",
                                                     "tang_khong_co", "phong_cam_cam", "trung_ma"}


def test_de_xuat_khong_tao_phien_ban_moi(client):
    """Đề xuất là đọc thuần: không tạo phiên bản mới của dự án."""
    _login(client)
    pid = _project(client, NHA_O)
    before = client.get(f"/api/projects/{pid}/versions", headers=csrf(client)).json()
    _propose(client, pid)
    after = client.get(f"/api/projects/{pid}/versions", headers=csrf(client)).json()
    assert len(before) == len(after)
