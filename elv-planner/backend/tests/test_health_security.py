"""Health check, header bảo mật, lỗi trả JSON tiếng Việt."""

from __future__ import annotations


def test_health_khong_can_dang_nhap(client):
    response = client.get("/api/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["db"] == "ok"
    assert body["version"]


def test_header_bao_mat_co_mat(client):
    response = client.get("/api/health")

    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    csp = response.headers["Content-Security-Policy"]
    assert "frame-ancestors 'none'" in csp
    assert "default-src 'self'" in csp


def test_api_khong_duoc_cache(client):
    response = client.get("/api/health")

    assert response.headers["Cache-Control"] == "no-store"


def test_duong_dan_api_khong_ton_tai_tra_json_tieng_viet(client):
    response = client.get("/api/khong-co-duong-dan")

    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/json")
    assert response.json()["detail"] == "Không tìm thấy."


def test_request_id_duoc_tra_ve(client):
    response = client.get("/api/health", headers={"X-Request-ID": "abc-123"})

    assert response.headers["X-Request-ID"] == "abc-123"
