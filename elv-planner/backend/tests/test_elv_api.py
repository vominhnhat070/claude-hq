"""API: phân tích DXF có thiết bị ELV rồi đề xuất từ bản vẽ (POST proposal với from_drawing)."""

from __future__ import annotations

import io

from tests.helpers import csrf, login_as
from tests.test_elv_layout import _two_floor_doc


def _dxf_bytes() -> bytes:
    buf = io.StringIO()
    _two_floor_doc().write(buf)
    return buf.getvalue().encode("utf-8")


def _setup(client):
    login_as(client, "an-elv")
    project = client.post("/api/projects", json={"name": "ELV bản vẽ", "building_type": "showroom"},
                          headers=csrf(client))
    assert project.status_code == 201, project.text
    pid = project.json()["id"]
    up = client.post(f"/api/projects/{pid}/upload", files={"file": ("elv.dxf", _dxf_bytes(), "application/octet-stream")},
                     headers=csrf(client))
    assert up.status_code == 201, up.text
    return pid, up.json()["file_id"]


def test_phan_tich_tra_elv_layout_va_de_xuat_tu_ban_ve(client):
    pid, file_id = _setup(client)
    analyzed = client.post(f"/api/projects/{pid}/analyze", json={"file_id": file_id}, headers=csrf(client))
    assert analyzed.status_code == 200, analyzed.text
    data = analyzed.json()
    assert len(data["elv_layout"]["devices"]) == 4
    assert data["elv_layout"]["rack"]["floor_id"] == "F2"
    assert all(f["risers"] for f in data["plan"]["floors"])  # trục đứng vào mặt bằng, mỗi tầng một

    saved = client.put(f"/api/projects/{pid}", json={"plan": data["plan"]}, headers=csrf(client))
    assert saved.status_code == 200, saved.text
    proposal = client.post(f"/api/projects/{pid}/proposal", json={"from_drawing": True}, headers=csrf(client))
    assert proposal.status_code == 200, proposal.text
    body = proposal.json()
    assert body["source"] == "drawing"
    assert body["summary"]["by_type"] == {"camera_dome": 2, "camera_body": 0, "ap": 2, "rack": 1}
    assert body["rack"]["floor_id"] == "F2"


def test_de_xuat_tu_ban_ve_khi_chua_phan_tich_bao_409(client):
    login_as(client, "an-elv2")
    project = client.post("/api/projects", json={"name": "Trống", "building_type": "nha_o"}, headers=csrf(client))
    pid = project.json()["id"]
    response = client.post(f"/api/projects/{pid}/proposal", json={"from_drawing": True}, headers=csrf(client))
    assert response.status_code == 409
