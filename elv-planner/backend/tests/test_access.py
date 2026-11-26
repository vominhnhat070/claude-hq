"""Phân quyền: người dùng không thấy dự án của người khác (404), admin thấy tất cả."""

from __future__ import annotations

from tests.helpers import csrf, login_as


def _create_as_current_user(client, name: str) -> int:
    response = client.post("/api/projects", json={"name": name}, headers=csrf(client))
    assert response.status_code == 201, response.text
    return response.json()["id"]


def test_user_a_khong_thay_du_an_cua_user_b(client):
    login_as(client, "user_b")
    project_id = _create_as_current_user(client, "Của B")
    login_as(client, "user_a")

    assert client.get(f"/api/projects/{project_id}").status_code == 404
    assert client.put(
        f"/api/projects/{project_id}", json={"name": "Chiếm"}, headers=csrf(client)
    ).status_code == 404
    assert client.delete(f"/api/projects/{project_id}", headers=csrf(client)).status_code == 404
    assert client.get(f"/api/projects/{project_id}/versions").status_code == 404
    assert client.post(
        f"/api/projects/{project_id}/versions/1/restore", headers=csrf(client)
    ).status_code == 404
    assert client.delete(f"/api/projects/{project_id}/files", headers=csrf(client)).status_code == 404


def test_khong_lo_su_ton_tai_cua_du_an(client):
    login_as(client, "user_c")
    missing = client.get("/api/projects/999999")
    login_as(client, "user_d")
    other = client.get("/api/projects/999999")

    assert missing.status_code == other.status_code == 404
    assert missing.json() == other.json()


def test_admin_thay_du_an_cua_moi_nguoi(client):
    login_as(client, "user_e")
    project_id = _create_as_current_user(client, "Của E")
    login_as(client, "quan_tri", role="admin")

    assert client.get(f"/api/projects/{project_id}").status_code == 200
    ids = [p["id"] for p in client.get("/api/projects").json()]
    assert project_id in ids


def test_admin_co_the_loc_chi_du_an_cua_minh(client):
    login_as(client, "user_f")
    _create_as_current_user(client, "Của F")
    login_as(client, "quan_tri_2", role="admin")
    mine_id = _create_as_current_user(client, "Của admin")

    mine = client.get("/api/projects?mine=1").json()

    assert [p["id"] for p in mine] == [mine_id]
