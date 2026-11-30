"""POST /analyze với wall_boxes: khung tường AEC đọc từ AutoCAD đính kèm DXF."""

from __future__ import annotations

import io

import ezdxf
import pytest

from tests.helpers import csrf, login_as

BOXES = [
    [-200, -200, 4200, 0], [-200, 4000, 4200, 4200], [-200, 0, 0, 4000], [4000, 0, 4200, 4000],
]


def _dxf_chi_co_nhan() -> bytes:
    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = 4
    doc.modelspace().add_text("Phòng khách", dxfattribs={"height": 200}).set_placement((2000, 2000))
    buf = io.StringIO()
    doc.write(buf)
    return buf.getvalue().encode("utf-8")


def _project(client) -> int:
    response = client.post("/api/projects", json={"name": "Tuong AEC", "building_type": "nha_o"},
                           headers=csrf(client))
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _upload(client, project_id) -> str:
    response = client.post(f"/api/projects/{project_id}/upload",
                           files={"file": ("ban-ve.dxf", _dxf_chi_co_nhan(), "application/octet-stream")},
                           headers=csrf(client))
    assert response.status_code == 201, response.text
    return response.json()["file_id"]


def _analyze(client, project_id, file_id, **extra):
    return client.post(f"/api/projects/{project_id}/analyze", json={"file_id": file_id, **extra},
                       headers=csrf(client))


@pytest.fixture
def setup(client):
    login_as(client, "an-trong")
    project = _project(client)
    return project, _upload(client, project)


def test_khong_co_tuong_thi_khong_tim_thay_phong(client, setup):
    project, file_id = setup
    assert _analyze(client, project, file_id).status_code == 422


def test_gui_khung_tuong_thi_dung_duoc_phong(client, setup):
    project, file_id = setup
    response = _analyze(client, project, file_id, wall_boxes=BOXES)
    assert response.status_code == 200, response.text
    data = response.json()
    codes = [w["code"] for w in data.get("warnings", [])]
    assert "walls_from_autocad" in codes


def test_khung_tuong_duoc_luu_va_dung_lai_o_lan_sau(client, setup):
    project, file_id = setup
    assert _analyze(client, project, file_id, wall_boxes=BOXES).status_code == 200
    again = _analyze(client, project, file_id)  # không gửi lại khung
    assert again.status_code == 200, again.text
    codes = [w["code"] for w in again.json().get("warnings", [])]
    assert "walls_from_autocad" in codes


def test_gui_danh_sach_rong_thi_bo_tuong_da_luu(client, setup):
    project, file_id = setup
    assert _analyze(client, project, file_id, wall_boxes=BOXES).status_code == 200
    assert _analyze(client, project, file_id, wall_boxes=[]).status_code == 422  # quay lại: không có tường nào


@pytest.mark.parametrize("bad", [[[1, 2, 3]], [[1, 2, 3, "a"]], [[0, 0, 1e12, 5]]])
def test_khung_sai_dinh_dang_bi_tu_choi(client, setup, bad):
    project, file_id = setup
    assert _analyze(client, project, file_id, wall_boxes=bad).status_code == 422


def test_qua_nhieu_khung_bi_tu_choi(client, setup):
    project, file_id = setup
    many = [[0, 0, 1000, 200]] * 5001
    assert _analyze(client, project, file_id, wall_boxes=many).status_code == 422


def _bat_autocad(monkeypatch, walls, drawing="mat-bang.dwg", reason=""):
    from app.analysis import autocad_link
    from app.settings import get_settings

    monkeypatch.setattr(get_settings(), "autocad_python", "python-gia", raising=False)
    result = ({"drawing": drawing, "walls": walls}, "") if walls else (None, reason)
    monkeypatch.setattr(autocad_link, "read_open_drawing_walls", lambda *_a, **_k: result)


def test_tu_doc_tuong_tu_autocad_khi_chua_co_tuong(client, setup, monkeypatch):
    project, file_id = setup
    _bat_autocad(monkeypatch, BOXES)
    response = _analyze(client, project, file_id)
    assert response.status_code == 200, response.text
    codes = [w["code"] for w in response.json()["warnings"]]
    assert "walls_read_from_autocad" in codes and "walls_from_autocad" in codes


def test_autocad_khong_san_sang_thi_bao_va_van_chay(client, setup, monkeypatch):
    project, file_id = setup
    _bat_autocad(monkeypatch, None, reason="chưa mở AutoCAD")
    response = _analyze(client, project, file_id)
    assert response.status_code == 422  # DXF chỉ có nhãn, không có tường: như khi tắt tính năng


def test_khong_doc_autocad_khi_read_autocad_false(client, setup, monkeypatch):
    project, file_id = setup
    _bat_autocad(monkeypatch, BOXES)
    assert _analyze(client, project, file_id, read_autocad=False).status_code == 422


def test_tuong_autocad_khac_ban_ve_bi_bo_qua(client, setup, monkeypatch):
    project, file_id = setup
    far = [[x + 500000, y + 500000, x2 + 500000, y2 + 500000] for x, y, x2, y2 in BOXES]
    response = _analyze(client, project, file_id, wall_boxes=far)
    assert response.status_code == 422  # tường bị bỏ vì không trùng nhãn nên không còn phòng nào
