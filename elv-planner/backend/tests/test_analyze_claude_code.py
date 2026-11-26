"""POST /analyze với engine=claude_code và gợi ý chất lượng (chế độ kết hợp).

Không gọi Claude Code thật: hàm chạy được thay bằng bản giả.
"""

from __future__ import annotations

import io
import json

import ezdxf
import pytest

from app.analysis import claude_code
from app.errors import AppError
from app.settings import get_settings
from tests.helpers import ROOT, csrf, login_as

SAMPLE_PLAN = json.loads((ROOT / "samples" / "nha-o-1-tang.plan.json").read_text(encoding="utf-8"))


def _project(client) -> int:
    response = client.post("/api/projects", json={"name": "Claude Code", "building_type": "nha_o"},
                           headers=csrf(client))
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _dxf_with_room() -> bytes:
    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = 4
    msp = doc.modelspace()
    h = 50
    for xa, ya, xb, yb in [(-h, -h, 4000 + h, h), (4000 - h, -h, 4000 + h, 4000 + h),
                           (-h, 4000 - h, 4000 + h, 4000 + h), (-h, -h, h, 4000 + h)]:
        msp.add_lwpolyline([(xa, ya), (xb, ya), (xb, yb), (xa, yb)], close=True, dxfattribs={"layer": "TUONG"})
    msp.add_text("Phòng khách", dxfattribs={"height": 200}).set_placement((2000, 2000))
    buf = io.StringIO()
    doc.write(buf)
    return buf.getvalue().encode("utf-8")


def _upload(client, project_id) -> str:
    response = client.post(f"/api/projects/{project_id}/upload",
                           files={"file": ("ban-ve.dxf", _dxf_with_room(), "application/octet-stream")},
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


def test_phan_tich_thuong_tra_ve_goi_y_chat_luong(client, setup):
    project, file_id = setup
    response = _analyze(client, project, file_id)
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["source"] == "dxf"
    assert set(data["quality"]) == {"suggest", "reasons", "claude_code_available"}
    assert data["quality"]["suggest"] is False  # bản vẽ đơn giản đọc tốt, không cần Claude Code
    assert data["quality"]["claude_code_available"] is False


def test_che_do_claude_code_tat_thi_tu_choi_403(client, setup):
    project, file_id = setup
    response = _analyze(client, project, file_id, engine="claude_code")
    assert response.status_code == 403, response.text
    assert "CLAUDE_CODE_ENABLED" in response.json()["detail"]


def test_engine_la_gia_tri_la_bi_tu_choi_422(client, setup):
    project, file_id = setup
    assert _analyze(client, project, file_id, engine="khac").status_code == 422


def test_phan_tich_bang_claude_code_luu_nguon_va_khong_tru_han_muc(client, setup, monkeypatch):
    project, file_id = setup
    settings = get_settings()
    monkeypatch.setattr(settings, "claude_code_enabled", True)
    captured = {}

    def fake_run(dxf_path, baseline, *, exe, timeout_s, model=None):
        captured["baseline_rooms"] = sum(len(f["rooms"]) for f in baseline["plan"]["floors"])
        captured["dxf_exists"] = dxf_path.is_file()
        plan = json.loads(json.dumps(SAMPLE_PLAN))
        return {
            "plan": plan, "warnings": [{"code": "claude_code_unverified", "message": "x",
                                         "severity": "warning", "ref": None}],
            "scale": {"mm_per_px": 1.0, "samples": 0, "spread": 0.0, "assumed": True},
            "source": "claude_code",
        }

    monkeypatch.setattr(claude_code, "run_claude_code", fake_run)
    before = client.get("/api/auth/me").json()["ai_calls_remaining_today"]
    response = _analyze(client, project, file_id, engine="claude_code")
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["source"] == "claude_code"
    assert captured == {"baseline_rooms": 1, "dxf_exists": True}
    assert data["ai_calls_remaining_today"] == before  # không trừ hạn mức API
    detail = client.get(f"/api/projects/{project}").json()
    assert detail["analysis"]["source"] == "claude_code"


def test_loi_cua_claude_code_duoc_tra_nguyen_ma_loi(client, setup, monkeypatch):
    project, file_id = setup
    monkeypatch.setattr(get_settings(), "claude_code_enabled", True)

    def boom(*args, **kwargs):
        raise AppError(503, "Không tìm thấy Claude Code trên máy.")

    monkeypatch.setattr(claude_code, "run_claude_code", boom)
    response = _analyze(client, project, file_id, engine="claude_code")
    assert response.status_code == 503
    assert "Claude Code" in response.json()["detail"]
