"""Giới hạn kích thước body, độ sâu JSON (<= 50)."""

from __future__ import annotations

import pytest

import app.body_limit as body_limit
from app.body_limit import json_depth
from app.settings import get_settings
from tests.helpers import csrf, login_as


def test_do_sau_json_don_gian():
    assert json_depth(b'{"a": 1}') == 1
    assert json_depth(b"[[1]]") == 2
    assert json_depth(b'{"a": [{"b": []}]}') == 4


def test_json_khong_co_cau_truc_co_do_sau_0():
    assert json_depth(b"1") == 0
    assert json_depth(b'"chuoi"') == 0


def test_ngoac_trong_chuoi_khong_duoc_tinh():
    assert json_depth(b'{"a": "[[[[[["}') == 1


def test_dau_ngoac_kep_da_escape_khong_ket_thuc_chuoi_som():
    assert json_depth(b'{"a": "x\\"[[[" }') == 1


def test_body_qua_gioi_han_json_bi_tra_413(client):
    big = "a" * (3 * 1024 * 1024)

    response = client.post(
        "/api/auth/login",
        json={"username": "x", "password": big},
    )

    assert response.status_code == 413
    assert "lớn" in response.json()["detail"]


def test_body_khong_co_content_length_van_bi_chan(client):
    def chunks():
        yield b'{"username": "'
        for _ in range(48):
            yield b"a" * 65536
        yield b'", "password": "x"}'

    response = client.post(
        "/api/auth/login",
        content=chunks(),
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 413


def test_json_sau_hon_50_cap_bi_tu_choi(client):
    deep = b"[" * 51 + b"]" * 51

    response = client.post(
        "/api/auth/login",
        content=deep,
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 422
    assert "lồng nhau" in response.json()["detail"]


def test_json_dung_50_cap_khong_bi_chan_do_sau(client):
    deep = b"[" * 50 + b"]" * 50

    response = client.post(
        "/api/auth/login",
        content=deep,
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 422
    assert "lồng nhau" not in response.json()["detail"]


def test_upload_dung_gioi_han_rieng_upload_max_mb(client, monkeypatch):
    fake = get_settings().model_copy(update={"upload_max_mb": 1})
    monkeypatch.setattr(body_limit, "get_settings", lambda: fake)
    login_as(client, "tai_len")
    payload = b"x" * (2 * 1024 * 1024)

    response = client.post(
        "/api/projects/1/files",
        content=payload,
        headers={**csrf(client), "Content-Type": "multipart/form-data; boundary=abc"},
    )

    assert response.status_code == 413


def test_json_van_dung_gioi_han_2mb_khi_upload_max_nho(client, monkeypatch):
    fake = get_settings().model_copy(update={"upload_max_mb": 1})
    monkeypatch.setattr(body_limit, "get_settings", lambda: fake)
    payload = {"username": "x", "password": "a" * (1536 * 1024)}

    response = client.post("/api/auth/login", json=payload)

    assert response.status_code != 413


@pytest.mark.parametrize("raw", [b"[" * 51 + b"]" * 51])
def test_json_depth_bi_tu_choi_qua_chan_ham_truc_tiep(raw):
    assert json_depth(raw) == 51
