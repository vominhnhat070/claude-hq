"""CSRF double-submit và kiểm tra Origin."""

from __future__ import annotations

from tests.helpers import csrf, login, login_as


def test_post_thieu_token_csrf_bi_chan(client):
    login_as(client, "an")

    response = client.post("/api/projects", json={"name": "Dự án A"})

    assert response.status_code == 403
    assert "Phiên làm việc" in response.json()["detail"]


def test_token_csrf_sai_bi_chan(client):
    login_as(client, "bao")

    response = client.post(
        "/api/projects", json={"name": "Dự án B"}, headers={"X-CSRF-Token": "gia-mao"}
    )

    assert response.status_code == 403


def test_token_csrf_dung_duoc_cho_phep(client):
    login_as(client, "cuong")

    response = client.post("/api/projects", json={"name": "Dự án C"}, headers=csrf(client))

    assert response.status_code == 201


def test_origin_la_bi_chan_du_co_token(client):
    login_as(client, "duc")

    response = client.post(
        "/api/projects",
        json={"name": "Dự án D"},
        headers={**csrf(client), "Origin": "https://evil.example"},
    )

    assert response.status_code == 403


def test_dang_nhap_tu_origin_la_bi_chan(client):
    login_as(client, "hanh")

    response = client.post(
        "/api/auth/login",
        json={"username": "hanh", "password": "Mat-khau-kiem-thu-2026"},
        headers={"Origin": "https://evil.example"},
    )

    assert response.status_code == 403


def test_request_dau_tien_tra_cookie_csrf(client):
    response = client.get("/api/health")

    assert response.status_code == 200
    assert client.cookies.get("csrf_token")


def test_dang_nhap_khong_can_token_csrf(client):
    from tests.helpers import make_user

    make_user("khai")

    assert login(client, "khai").status_code == 200
