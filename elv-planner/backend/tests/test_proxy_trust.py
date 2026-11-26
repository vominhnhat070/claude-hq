"""Tin cậy proxy: chỉ IP của Caddy được phép cung cấp X-Forwarded-For.

Mô phỏng đúng ngăn xếp triển khai: uvicorn --proxy-headers với FORWARDED_ALLOW_IPS = IP Caddy.
Kịch bản kiểm chứng (ASSUMPTIONS.md mục 6): 20 lần đăng nhập sai, mỗi lần một X-Forwarded-For
khác nhau, phải bị 429 ở lần thứ 11 (giới hạn tốc độ theo IP thật).
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from app.limiter import limiter
from app.main import create_app

CADDY_IP = "172.30.10.10"  # khớp ipv4_address của caddy trong docker-compose.yml
ATTACKER_IP = "198.51.100.7"
RATE_LIMIT_MSG = "Bạn gửi quá nhiều yêu cầu."


@pytest.fixture
def rate_limit_on():
    previous = limiter.enabled
    limiter.reset()
    limiter.enabled = True
    yield
    limiter.reset()
    limiter.enabled = previous


def _client(peer: str, trusted: str) -> TestClient:
    stack = ProxyHeadersMiddleware(create_app(), trusted_hosts=trusted)
    return TestClient(
        stack,
        base_url="http://localhost",
        client=(peer, 40000),
        headers={"Origin": "http://localhost"},
    )


def _login_round(client: TestClient, forwarded_for) -> list:
    responses = []
    for i in range(11):
        responses.append(
            client.post(
                "/api/auth/login",
                json={"username": f"ma-so-{i}", "password": "sai-mat-khau-xyz"},
                headers={"X-Forwarded-For": forwarded_for(i)},
            )
        )
    return responses


def test_xff_gia_mao_tu_peer_khong_tin_cay_khong_co_tac_dung(rate_limit_on):
    with _client(ATTACKER_IP, trusted=CADDY_IP) as client:
        responses = _login_round(client, lambda i: f"10.{i}.0.1")

    assert [r.status_code for r in responses[:10]] == [401] * 10
    assert responses[10].status_code == 429
    assert RATE_LIMIT_MSG in responses[10].json()["detail"]


def test_caddy_ghi_de_xff_bang_ip_that_van_dem_dung_nguoi(rate_limit_on):
    # Caddy (header_up X-Forwarded-For {remote_host}) ghi đè header bằng IP thật của người dùng.
    with _client(CADDY_IP, trusted=CADDY_IP) as client:
        responses = _login_round(client, lambda i: ATTACKER_IP)

    assert responses[10].status_code == 429


def test_caddy_noi_them_xff_van_lay_dung_ip_khong_tin_cay(rate_limit_on):
    # Nếu header bị nối thêm: "10.i.0.1, 198.51.100.7". uvicorn lấy IP không tin cậy ở bên phải.
    with _client(CADDY_IP, trusted=CADDY_IP) as client:
        responses = _login_round(client, lambda i: f"10.{i}.0.1, {ATTACKER_IP}")

    assert responses[10].status_code == 429


def test_cau_hinh_cu_tin_moi_proxy_cho_phep_vuot_gioi_han(rate_limit_on):
    # Ghi nhận lỗ hổng đã sửa: FORWARDED_ALLOW_IPS="*" để XFF giả mạo đổi được khóa đếm.
    with _client(ATTACKER_IP, trusted="*") as client:
        responses = _login_round(client, lambda i: f"10.{i}.0.1")

    assert all(r.status_code == 401 for r in responses)
