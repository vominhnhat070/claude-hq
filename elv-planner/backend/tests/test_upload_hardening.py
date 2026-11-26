"""Gia cố tải lên và xem trước: xử lý ngoài event loop, ghi nguyên tử và dọn khi lỗi, DWG mặc định tắt ở
production, giới hạn dung lượng DXF, kiểm tra số trang PDF cả khi mô phỏng, Cache-Control của xem trước."""

from __future__ import annotations

import asyncio
import io
from pathlib import Path

import pytest
from PIL import Image

import app.routers.analysis as analysis_router
from app.analysis import converters
from app.services.uploads import uploads_dir
from app.settings import get_settings
from tests.helpers import ROOT, csrf, login_as

SAMPLE_DXF = ROOT / "samples" / "nha-o-1-tang.dxf"


def _project(client) -> int:
    response = client.post("/api/projects", json={"name": "Tải lên gia cố"}, headers=csrf(client))
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _pdf_bytes(pages: int) -> bytes:
    buf = io.BytesIO()
    frames = [Image.new("RGB", (200, 200), (255, 255, 255)) for _ in range(pages)]
    frames[0].save(buf, format="PDF", save_all=True, append_images=frames[1:])
    return buf.getvalue()


def _upload(client, project_id, name, data, ctype="application/octet-stream"):
    return client.post(
        f"/api/projects/{project_id}/upload", files={"file": (name, data, ctype)}, headers=csrf(client)
    )


def _files_in(project_id: int) -> set[str]:
    folder = uploads_dir() / str(project_id)
    return {p.name for p in folder.iterdir()} if folder.exists() else set()


@pytest.fixture
def owner(client):
    login_as(client, "tai_len_gia_co")
    return _project(client)


# ---------------------------------------------------------------- không chặn event loop
def test_xu_ly_file_chay_ngoai_event_loop(client, owner, monkeypatch):
    seen = {}

    def fake_prepare(kind, original, folder, file_id):
        try:
            asyncio.get_running_loop()
            seen["on_loop"] = True
        except RuntimeError:
            seen["on_loop"] = False
        return {"entities": 1}

    monkeypatch.setattr(analysis_router, "_prepare", fake_prepare)
    response = _upload(client, owner, "nha-o-1-tang.dxf", SAMPLE_DXF.read_bytes())
    assert response.status_code == 201, response.text
    assert seen == {"on_loop": False}


# ---------------------------------------------------------------- ghi nguyên tử, dọn khi lỗi
def test_loi_bat_ky_khong_de_lai_file_do_do(client, owner, monkeypatch):
    before = _files_in(owner)

    def boom(kind, original, folder, file_id):
        raise RuntimeError("lỗi bất ngờ")

    monkeypatch.setattr(analysis_router, "_prepare", boom)
    with pytest.raises(RuntimeError):
        _upload(client, owner, "nha-o-1-tang.dxf", SAMPLE_DXF.read_bytes())
    assert _files_in(owner) == before


def test_khong_con_file_tam_sau_khi_tai_len_thanh_cong(client, owner):
    response = _upload(client, owner, "nha-o-1-tang.dxf", SAMPLE_DXF.read_bytes())
    assert response.status_code == 201
    assert not [name for name in _files_in(owner) if name.endswith(".tmp")]


# ---------------------------------------------------------------- DWG mặc định tắt ở production
def test_dwg_mac_dinh_tat_o_production(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "env", "production")
    monkeypatch.setattr(settings, "dwg_conversion_enabled", None)
    assert converters.dwg_enabled() is False


def test_dwg_bat_ro_rang_o_production_thi_bat(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "env", "production")
    monkeypatch.setattr(settings, "dwg_conversion_enabled", True)
    assert converters.dwg_enabled() is True


def test_dwg_o_moi_truong_thu_nghiem_mac_dinh_bat(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "env", "test")
    monkeypatch.setattr(settings, "dwg_conversion_enabled", None)
    assert converters.dwg_enabled() is True


def test_tai_len_dwg_khi_tat_tra_422_ro_rang(client, owner, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "env", "production")
    monkeypatch.setattr(settings, "dwg_conversion_enabled", False)
    response = _upload(client, owner, "ban-ve.dwg", b"AC1027" + b"\x00" * 200)
    assert response.status_code == 422
    assert "DWG" in response.json()["detail"] and "DXF" in response.json()["detail"]


def test_chuyen_dwg_khi_tat_bi_tu_choi_trong_lop_chuyen_doi(monkeypatch, tmp_path):
    settings = get_settings()
    monkeypatch.setattr(settings, "env", "production")
    monkeypatch.setattr(settings, "dwg_conversion_enabled", False)
    src = tmp_path / "a.dwg"
    src.write_bytes(b"AC1027")
    with pytest.raises(Exception) as info:
        converters.convert_dwg_to_dxf(src, tmp_path / "a.dxf")
    assert getattr(info.value, "status_code", None) == 422


# ---------------------------------------------------------------- giới hạn dung lượng DXF
def test_dxf_qua_dung_luong_rieng_bi_tu_choi_413(client, owner, monkeypatch):
    monkeypatch.setattr(get_settings(), "dxf_max_mb", 1)
    header = b"0\nSECTION\n2\nHEADER\n9\n$ACADVER\n1\nAC1027\n0\nENDSEC\n0\nEOF\n"
    data = header + b" " * (2 * 1024 * 1024)
    response = _upload(client, owner, "lon.dxf", data)
    assert response.status_code == 413


# ---------------------------------------------------------------- PDF: kiểm tra số trang cả khi mô phỏng
def test_mo_phong_pdf_vuot_so_trang_bi_tu_choi(client, owner):
    response = _upload(client, owner, "mot-trang.pdf", _pdf_bytes(1), ctype="application/pdf")
    file_id = response.json()["file_id"]
    body = client.post(
        f"/api/projects/{owner}/analyze", json={"file_id": file_id, "page": 2}, headers=csrf(client)
    )
    assert body.status_code == 422
    assert "PDF chỉ có 1 trang" in body.json()["detail"]


# ---------------------------------------------------------------- xem trước: Cache-Control
def test_xem_truoc_giu_cache_control_rieng_tu(client, owner):
    file_id = _upload(client, owner, "nha-o-1-tang.dxf", SAMPLE_DXF.read_bytes()).json()["file_id"]
    preview = client.get(f"/api/projects/{owner}/files/{file_id}/preview")
    assert preview.status_code == 200
    assert preview.headers["cache-control"] == "private, max-age=600"


def test_api_khac_van_no_store(client, owner):
    response = client.get(f"/api/projects/{owner}")
    assert response.headers["cache-control"] == "no-store"
