"""Quản lý người dùng: chỉ admin, không tự khóa chính mình, đổi mật khẩu vô hiệu phiên cũ."""

from __future__ import annotations

from tests.helpers import PASSWORD, csrf, login, login_as, make_user


def test_user_thuong_khong_vao_duoc_quan_tri(client):
    login_as(client, "thuong")

    assert client.get("/api/admin/users").status_code == 403
    assert client.post(
        "/api/admin/users",
        json={"username": "nguoi-moi", "full_name": "Người mới", "password": PASSWORD},
        headers=csrf(client),
    ).status_code == 403


def test_admin_tao_nguoi_dung_moi_va_dang_nhap_duoc(client):
    login_as(client, "boss", role="admin")

    response = client.post(
        "/api/admin/users",
        json={
            "username": "nhan.vien",
            "full_name": "Nhân viên",
            "password": "Mat-khau-moi-2026",
            "role": "user",
        },
        headers=csrf(client),
    )

    assert response.status_code == 201
    body = response.json()
    assert body["username"] == "nhan.vien"
    assert "password" not in body and "password_hash" not in body
    client.cookies.clear()
    assert login(client, "nhan.vien", "Mat-khau-moi-2026").status_code == 200


def test_ten_dang_nhap_trung_bi_tu_choi(client):
    make_user("trung")
    login_as(client, "boss2", role="admin")

    response = client.post(
        "/api/admin/users",
        json={"username": "trung", "full_name": "Trùng", "password": PASSWORD},
        headers=csrf(client),
    )

    assert response.status_code == 409
    assert "đã tồn tại" in response.json()["detail"]


def test_mat_khau_qua_ngan_bi_tu_choi(client):
    login_as(client, "boss3", role="admin")

    response = client.post(
        "/api/admin/users",
        json={"username": "ngan", "full_name": "Ngắn", "password": "123456"},
        headers=csrf(client),
    )

    assert response.status_code == 422
    assert "10 ký tự" in response.json()["detail"]


def test_admin_khong_the_tu_khoa_chinh_minh(client):
    login_as(client, "boss4", role="admin")
    me = client.get("/api/auth/me").json()

    response = client.patch(
        f"/api/admin/users/{me['id']}", json={"is_active": False}, headers=csrf(client)
    )

    assert response.status_code == 400


def test_khoa_nguoi_dung_thi_khong_dang_nhap_duoc(client):
    login_as(client, "boss5", role="admin")
    target_id = make_user("tam_khoa")

    response = client.patch(
        f"/api/admin/users/{target_id}", json={"is_active": False}, headers=csrf(client)
    )

    assert response.status_code == 200
    client.cookies.clear()
    assert login(client, "tam_khoa").status_code == 401


def test_doi_mat_khau_vo_hieu_hoa_phien_cu(client):
    target_id = make_user("doi_mk")
    login_as(client, "boss6", role="admin")
    client.post("/api/auth/logout", headers=csrf(client))
    login(client, "doi_mk")
    assert client.get("/api/auth/me").status_code == 200
    login_as(client, "boss7", role="admin")  # admin đổi mật khẩu người khác

    response = client.patch(
        f"/api/admin/users/{target_id}",
        json={"password": "Mat-khau-doi-moi-2026"},
        headers=csrf(client),
    )

    assert response.status_code == 200
    client.cookies.clear()
    login(client, "doi_mk", "Mat-khau-doi-moi-2026")
    assert client.get("/api/auth/me").status_code == 200


def test_danh_sach_nguoi_dung_cho_admin(client):
    login_as(client, "boss8", role="admin")
    make_user("khac")

    users = client.get("/api/admin/users").json()

    assert {u["username"] for u in users} >= {"boss8", "khac"}
    assert all("password_hash" not in u for u in users)
