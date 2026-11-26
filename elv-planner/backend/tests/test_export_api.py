"""API xuất: POST và GET /api/projects/{id}/export/{dxf,xlsx,pdf}, /export/summary.

Kiểm: 409 tiếng Việt khi thiếu dữ liệu, 404 cho người khác, CSRF, tên tải về an toàn (filename*=UTF-8''),
Content-Type đúng, file tạm trong DATA_DIR/exports/<id>/ với tên ngẫu nhiên, dọn theo RETENTION_DAYS.
"""

from __future__ import annotations

import copy
import io
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import unquote

import ezdxf
import openpyxl
import pypdfium2 as pdfium
import pytest

from app.export import storage
from tests.helpers import FORM_INPUTS, csrf, load_sample_plan, login, make_user

NHA_O = load_sample_plan("nha-o-1-tang.plan.json")
PW = "Mat-khau-kiem-thu-2026"


def _login(client, username="xuat"):
    make_user(username, full_name="Nguyễn Văn Kỹ thuật")
    assert login(client, username).status_code == 200


def _project(client, name="Nhà ở: Lê Lợi/2 (mẫu)", plan=None):
    pid = client.post("/api/projects", json={"name": name, "building_type": "nha_o"},
                      headers=csrf(client)).json()["id"]
    if plan is not None:
        response = client.put(f"/api/projects/{pid}", json={"plan": plan, "form_inputs": copy.deepcopy(FORM_INPUTS)},
                              headers=csrf(client))
        assert response.status_code == 200, response.text
    return pid


def _save_design(client, pid, plan):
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


def _full_project(client, name="Nhà ở: Lê Lợi/2 (mẫu)"):
    _login(client)
    pid = _project(client, name=name, plan=NHA_O)
    _save_design(client, pid, NHA_O)
    return pid


def _data_dir() -> Path:
    from app.settings import get_settings

    return get_settings().data_path


def test_chua_dang_nhap_tra_401(client):
    response = client.get("/api/projects/1/export/dxf")
    assert response.status_code == 401


def test_chua_co_mat_bang_tra_409_tieng_viet(client):
    _login(client)
    pid = _project(client)
    response = client.post(f"/api/projects/{pid}/export/xlsx", headers=csrf(client))
    assert response.status_code == 409, response.text
    assert "mặt bằng" in response.json()["detail"].lower()


def test_co_mat_bang_nhung_chua_co_thiet_bi_tra_409(client):
    _login(client)
    pid = _project(client, plan=NHA_O)
    for fmt in ("dxf", "xlsx", "pdf"):
        response = client.post(f"/api/projects/{pid}/export/{fmt}", headers=csrf(client))
        assert response.status_code == 409, (fmt, response.text)
        assert "thiết bị" in response.json()["detail"].lower()


def test_xuat_dxf_xlsx_pdf_post(client):
    pid = _full_project(client)
    dxf = client.post(f"/api/projects/{pid}/export/dxf", headers=csrf(client))
    assert dxf.status_code == 200, dxf.text
    assert dxf.headers["content-type"].startswith("image/vnd.dxf")
    assert ezdxf.read(io.StringIO(dxf.content.decode("utf-8"))).header["$INSUNITS"] == 4

    xlsx = client.post(f"/api/projects/{pid}/export/xlsx", headers=csrf(client))
    assert xlsx.status_code == 200, xlsx.text
    assert xlsx.headers["content-type"].startswith("application/vnd.openxmlformats")
    assert xlsx.content[:2] == b"PK"
    assert openpyxl.load_workbook(io.BytesIO(xlsx.content)).sheetnames[0] == "Tổng hợp"

    pdf = client.post(f"/api/projects/{pid}/export/pdf", headers=csrf(client))
    assert pdf.status_code == 200, pdf.text
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF-")
    assert len(pdfium.PdfDocument(pdf.content)) <= 2


def test_get_cung_tra_file(client):
    pid = _full_project(client)
    response = client.get(f"/api/projects/{pid}/export/pdf")
    assert response.status_code == 200
    assert response.content.startswith(b"%PDF-")


def test_content_disposition_an_toan_va_co_dau(client):
    pid = _full_project(client, name="Nhà ở: Lê Lợi/2 (mẫu)")
    response = client.post(f"/api/projects/{pid}/export/dxf", headers=csrf(client))
    disposition = response.headers["content-disposition"]
    assert disposition.startswith("attachment;")
    assert "filename*=UTF-8''" in disposition
    encoded = disposition.split("filename*=UTF-8''", 1)[1]
    name = unquote(encoded)
    assert name.endswith(".dxf")
    assert "Nhà ở" in name and "Lê Lợi" in name
    assert "/" not in name and ":" not in name
    ascii_part = re.search(r'filename="([^"]+)"', disposition).group(1)
    assert ascii_part.isascii() and ascii_part.endswith(".dxf")


def test_layer_style_underscore_va_gia_tri_sai(client):
    pid = _full_project(client)
    ok = client.post(f"/api/projects/{pid}/export/dxf?layer_style=underscore", headers=csrf(client))
    assert ok.status_code == 200
    doc = ezdxf.read(io.StringIO(ok.content.decode("utf-8")))
    assert "ELV-CAP_CAMERA" in doc.layers
    bad = client.post(f"/api/projects/{pid}/export/dxf?layer_style=lạ", headers=csrf(client))
    assert bad.status_code == 422


def test_thieu_csrf_bi_chan(client):
    pid = _full_project(client)
    response = client.post(f"/api/projects/{pid}/export/xlsx", headers={"X-CSRF-Token": "sai"})
    assert response.status_code == 403


def test_nguoi_khac_nhan_404(client):
    pid = _full_project(client)
    client.cookies.clear()
    make_user("nguoi-khac")
    assert login(client, "nguoi-khac").status_code == 200
    response = client.post(f"/api/projects/{pid}/export/pdf", headers=csrf(client))
    assert response.status_code == 404


def test_admin_xuat_duoc_du_an_cua_nguoi_khac(client):
    pid = _full_project(client)
    client.cookies.clear()
    make_user("quan-tri", role="admin")
    assert login(client, "quan-tri").status_code == 200
    response = client.post(f"/api/projects/{pid}/export/xlsx", headers=csrf(client))
    assert response.status_code == 200


def test_file_tam_nam_trong_exports_ten_ngau_nhien(client):
    pid = _full_project(client)
    response = client.post(f"/api/projects/{pid}/export/xlsx", headers=csrf(client))
    assert response.status_code == 200
    folder = _data_dir() / "exports" / str(pid)
    names = [f.name for f in folder.iterdir() if f.name.endswith(".xlsx")]
    assert names
    assert all(re.fullmatch(r"[0-9a-f]{32}\.xlsx", n) for n in names), names
    assert not any("Nhà" in n or "Lê" in n for n in names)
    assert not [f for f in folder.iterdir() if f.name.endswith(".tmp")]


def test_summary_liet_ke_dinh_dang_va_ly_do(client):
    _login(client)
    pid = _project(client)
    empty = client.get(f"/api/projects/{pid}/export/summary")
    assert empty.status_code == 200
    formats = {f["format"]: f for f in empty.json()["formats"]}
    assert set(formats) == {"dxf", "xlsx", "pdf"}
    assert all(not f["available"] and f["reason"] for f in formats.values())
    client.put(f"/api/projects/{pid}", json={"plan": NHA_O, "form_inputs": copy.deepcopy(FORM_INPUTS)},
               headers=csrf(client))
    no_devices = client.get(f"/api/projects/{pid}/export/summary").json()["formats"][0]
    assert no_devices["available"] is False and "thiết bị" in no_devices["reason"]
    _save_design(client, pid, NHA_O)
    ready = client.get(f"/api/projects/{pid}/export/summary").json()["formats"]
    assert all(f["available"] and f["reason"] is None for f in ready)


def test_don_dep_file_qua_han(tmp_path):
    root = tmp_path / "exports" / "3"
    root.mkdir(parents=True)
    old = root / ("a" * 32 + ".pdf")
    new = root / ("b" * 32 + ".pdf")
    old.write_bytes(b"x")
    new.write_bytes(b"y")
    now = datetime.now(timezone.utc)
    import os

    past = (now - timedelta(days=40)).timestamp()
    os.utime(old, (past, past))
    removed = storage.purge_expired(tmp_path / "exports", retention_days=30, now=now)
    assert removed == 1
    assert not old.exists() and new.exists()


def test_ten_tai_ve_bo_ky_tu_cam():
    name = storage.download_name("A/B:C*?\"<>|\x01 Nhà", "dxf", datetime(2026, 11, 20).date())
    assert name.endswith(".dxf") and "/" not in name and "\x01" not in name
    assert "Nhà" in name
    disposition = storage.content_disposition(name)
    assert "filename*=UTF-8''" in disposition and disposition.isascii()
