"""Tải lên và xem trước file bản vẽ: đuôi, magic bytes, kích thước, ảnh bom, PDF nhiều trang, DWG,
DXF hỏng, DXF quá nhiều thực thể, đường dẫn độc hại, quyền truy cập."""

from __future__ import annotations

import io
import re
from pathlib import Path

import pytest
from PIL import Image

from app.settings import get_settings
from app.services.uploads import uploads_dir
from tests.helpers import ROOT, csrf, login_as

SAMPLE_DXF = ROOT / "samples" / "nha-o-1-tang.dxf"
HEX32 = re.compile(r"^[0-9a-f]{32}$")


def _project(client, name="Nhà ở thử nghiệm") -> int:
    response = client.post(
        "/api/projects", json={"name": name, "building_type": "nha_o"}, headers=csrf(client)
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _png_bytes(size=(64, 48)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, (255, 255, 255)).save(buf, format="PNG")
    return buf.getvalue()


def _pdf_bytes(pages: int) -> bytes:
    buf = io.BytesIO()
    frames = [Image.new("RGB", (200, 200), (255, 255, 255)) for _ in range(pages)]
    frames[0].save(buf, format="PDF", save_all=True, append_images=frames[1:])
    return buf.getvalue()


def _upload(client, project_id: int, name: str, data: bytes, ctype: str = "application/octet-stream"):
    return client.post(
        f"/api/projects/{project_id}/upload",
        files={"file": (name, data, ctype)},
        headers=csrf(client),
    )


def _dxf_bytes() -> bytes:
    return SAMPLE_DXF.read_bytes()


@pytest.fixture
def owner(client):
    login_as(client, "an")
    return _project(client)


def test_tai_len_dxf_hop_le_tra_ve_metadata(client, owner):
    response = _upload(client, owner, "nha-o-1-tang.dxf", _dxf_bytes())

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["kind"] == "dxf"
    assert body["name"] == "nha-o-1-tang.dxf"
    assert body["size"] == len(_dxf_bytes())
    assert HEX32.match(body["file_id"])


def test_file_luu_ten_ngau_nhien_trong_thu_muc_du_an(client, owner):
    body = _upload(client, owner, "ban ve nha.dxf", _dxf_bytes()).json()
    folder = uploads_dir() / str(owner)
    stored = list(folder.glob(f"{body['file_id']}.dxf"))
    assert len(stored) == 1
    assert stored[0].name != "ban ve nha.dxf"


def test_ten_file_co_duong_dan_bi_lam_sach(client, owner):
    response = _upload(client, owner, "../../../../etc/passwd.dxf", _dxf_bytes())

    assert response.status_code == 201, response.text
    assert response.json()["name"] == "passwd.dxf"
    assert not (uploads_dir().parent / "etc").exists()


def test_duoi_khong_ho_tro_bi_tu_choi(client, owner):
    response = _upload(client, owner, "malware.exe", b"MZ\x90\x00" + b"x" * 100)

    assert response.status_code == 422
    assert "Chỉ nhận" in response.json()["detail"]


def test_content_type_gia_khong_duoc_tin(client, owner):
    """File văn bản có đuôi .exe nhưng Content-Type là ảnh vẫn bị từ chối."""
    response = _upload(client, owner, "x.exe", _dxf_bytes(), ctype="image/png")
    assert response.status_code == 422


def test_png_co_noi_dung_khong_khop_bi_tu_choi(client, owner):
    response = _upload(client, owner, "anh.png", b"<html>khong phai anh</html>")
    assert response.status_code == 422
    assert "không khớp" in response.json()["detail"]


def test_jpg_co_noi_dung_png_bi_tu_choi(client, owner):
    response = _upload(client, owner, "anh.jpg", _png_bytes())
    assert response.status_code == 422


def test_anh_png_hop_le_va_xem_truoc_duoc(client, owner):
    response = _upload(client, owner, "mat-bang.png", _png_bytes(), ctype="image/png")
    assert response.status_code == 201, response.text
    file_id = response.json()["file_id"]
    assert response.json()["kind"] == "image"

    preview = client.get(f"/api/projects/{owner}/files/{file_id}/preview")
    assert preview.status_code == 200
    assert preview.headers["content-type"] == "image/png"
    assert "default-src 'none'" in preview.headers["content-security-policy"]
    assert preview.headers["x-content-type-options"] == "nosniff"
    assert preview.content.startswith(b"\x89PNG")


def test_anh_bom_diem_anh_bi_tu_choi(client, owner):
    """Ảnh 9000 x 9000 (81 triệu điểm ảnh) vượt IMAGE_MAX_PIXELS, dù file PNG nhỏ."""
    buf = io.BytesIO()
    Image.new("L", (9000, 9000), 255).save(buf, format="PNG", optimize=False)
    response = _upload(client, owner, "bom.png", buf.getvalue())
    assert response.status_code == 422
    assert "điểm ảnh" in response.json()["detail"]


def test_pdf_nhieu_hon_5_trang_bi_tu_choi(client, owner):
    response = _upload(client, owner, "nhieu-trang.pdf", _pdf_bytes(6))
    assert response.status_code == 422
    assert "5 trang" in response.json()["detail"]


def test_pdf_mot_trang_hop_le(client, owner):
    response = _upload(client, owner, "mot-trang.pdf", _pdf_bytes(1))
    assert response.status_code == 201, response.text
    assert response.json()["kind"] == "pdf"


def test_dwg_thieu_cong_cu_tra_422_huong_dan(client, owner, monkeypatch):
    monkeypatch.setattr(get_settings(), "oda_converter_path", "")
    monkeypatch.setattr("app.analysis.converters.shutil.which", lambda _name: None)
    data = b"AC1027" + b"\x00" * 200
    response = _upload(client, owner, "ban-ve.dwg", data)

    assert response.status_code == 422
    detail = response.json()["detail"]
    assert "ODA_CONVERTER_PATH" in detail
    assert "dwg2dxf" in detail


def test_dwg_sai_magic_bi_tu_choi(client, owner):
    response = _upload(client, owner, "gia.dwg", b"khong phai dwg" * 10)
    assert response.status_code == 422


def test_dxf_hong_bi_tu_choi(client, owner):
    response = _upload(client, owner, "hong.dxf", b"0\nSECTION\n2\nENTITIES\n0\nLINE\n10\nabc\n")
    assert response.status_code == 422
    assert "DXF" in response.json()["detail"]


def test_dxf_nhi_phan_bi_tu_choi(client, owner):
    response = _upload(client, owner, "nhi-phan.dxf", b"AutoCAD Binary DXF\r\n\x1a\x00" + b"\x00" * 50)
    assert response.status_code == 422
    assert "ASCII" in response.json()["detail"]


def test_dxf_qua_nhieu_thuc_the_bi_tu_choi(client, owner, monkeypatch):
    monkeypatch.setattr(get_settings(), "dxf_max_entities", 100)
    response = _upload(client, owner, "nhieu.dxf", _dxf_bytes())
    assert response.status_code == 422
    assert "thực thể" in response.json()["detail"]


def test_file_qua_lon_bi_tu_choi_413(client, owner, monkeypatch):
    monkeypatch.setattr(get_settings(), "upload_max_mb", 1)
    response = _upload(client, owner, "to.dxf", b"0\nSECTION\n" + b"x" * (2 * 1024 * 1024))
    assert response.status_code == 413


def test_nguoi_khac_khong_tai_len_duoc(client, owner):
    login_as(client, "binh")
    response = _upload(client, owner, "nha-o-1-tang.dxf", _dxf_bytes())
    assert response.status_code == 404


def test_nguoi_khac_khong_xem_truoc_duoc(client, owner):
    file_id = _upload(client, owner, "nha-o-1-tang.dxf", _dxf_bytes()).json()["file_id"]
    login_as(client, "binh")
    assert client.get(f"/api/projects/{owner}/files/{file_id}/preview").status_code == 404


@pytest.mark.parametrize("bad_id", ["../../etc/passwd", "ABC", "a" * 31, "g" * 32])
def test_file_id_khong_hop_le_bi_tu_choi_404(client, owner, bad_id):
    assert client.get(f"/api/projects/{owner}/files/{bad_id}/preview").status_code == 404


def test_xem_truoc_dxf_tra_png(client, owner):
    file_id = _upload(client, owner, "nha-o-1-tang.dxf", _dxf_bytes()).json()["file_id"]
    preview = client.get(f"/api/projects/{owner}/files/{file_id}/preview")
    assert preview.status_code == 200
    assert preview.content.startswith(b"\x89PNG")


def test_chua_dang_nhap_bi_tu_choi(client):
    response = client.post("/api/projects/1/upload", files={"file": ("a.dxf", b"x", "text/plain")})
    assert response.status_code in (401, 403)  # 403 khi thiếu token CSRF, 401 khi có token


def test_file_da_luu_nam_trong_thu_muc_data(client, owner):
    body = _upload(client, owner, "nha-o-1-tang.dxf", _dxf_bytes()).json()
    stored = list((uploads_dir() / str(owner)).glob(f"{body['file_id']}.dxf"))
    assert stored and stored[0].is_file()
    assert Path(stored[0]).resolve().is_relative_to(Path(get_settings().data_path).resolve())
