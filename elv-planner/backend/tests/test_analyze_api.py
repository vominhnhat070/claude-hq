"""API analyze và kiểm tra plan: DXF, mô phỏng, AI (client giả), hạn mức, lỗi model, quyền truy cập."""

from __future__ import annotations

import io

import pytest
from PIL import Image

from app.analysis import vision
from app.settings import get_settings
from app.validation import validate_plan
from tests.helpers import ROOT, csrf, load_sample_plan, login_as
from tests.test_vision import ApiError, FakeClient, _answer

SAMPLE_DXF = ROOT / "samples" / "nha-o-1-tang.dxf"


def _project(client, name="Nhà thử analyze") -> int:
    response = client.post("/api/projects", json={"name": name, "building_type": "nha_o"}, headers=csrf(client))
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _upload(client, project_id, name, data, ctype="application/octet-stream"):
    response = client.post(
        f"/api/projects/{project_id}/upload", files={"file": (name, data, ctype)}, headers=csrf(client)
    )
    assert response.status_code == 201, response.text
    return response.json()["file_id"]


def _png_bytes(size=(1000, 800)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, (255, 255, 255)).save(buf, format="PNG")
    return buf.getvalue()


def _analyze(client, project_id, body):
    return client.post(f"/api/projects/{project_id}/analyze", json=body, headers=csrf(client))


@pytest.fixture
def owner(client):
    login_as(client, "an")
    return _project(client)


@pytest.fixture
def live_ai(monkeypatch):
    """Bật chế độ gọi thật giả lập: có khóa API, client trả về câu trả lời đã định sẵn."""
    settings = get_settings()
    monkeypatch.setattr(settings, "claude_api_key", "khoa-thu-nghiem")
    monkeypatch.setattr(settings, "elv_mock_ai", False)
    holder = {}

    def install(answers):
        fake = FakeClient(answers)
        holder["client"] = fake
        monkeypatch.setattr(vision, "make_client", lambda key: fake)
        return fake

    return install


def test_phan_tich_dxf_tra_mat_bang_hop_le(client, owner):
    file_id = _upload(client, owner, "nha-o-1-tang.dxf", SAMPLE_DXF.read_bytes())

    response = _analyze(client, owner, {"file_id": file_id})

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["source"] == "dxf"
    validate_plan(body["plan"])
    assert {"plan", "warnings", "scale", "ai_calls_remaining_today"} <= set(body)
    assert body["scale"]["assumed"] is False
    assert len(body["plan"]["floors"][0]["rooms"]) == 8
    assert body["ai_calls_remaining_today"] == 50


def test_phan_tich_dxf_khong_tru_han_muc_ai(client, owner):
    file_id = _upload(client, owner, "nha-o-1-tang.dxf", SAMPLE_DXF.read_bytes())
    before = _analyze(client, owner, {"file_id": file_id}).json()["ai_calls_remaining_today"]
    after = _analyze(client, owner, {"file_id": file_id}).json()["ai_calls_remaining_today"]
    assert before == after == 50


def test_anh_khong_co_khoa_api_chay_mo_phong_va_danh_dau(client, owner):
    file_id = _upload(client, owner, "mat-bang.png", _png_bytes(), ctype="image/png")

    response = _analyze(client, owner, {"file_id": file_id})

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["source"] == "mock"
    assert "mock_data" in {w["code"] for w in body["warnings"]}
    validate_plan(body["plan"])
    assert body["ai_calls_remaining_today"] == 50


def test_mo_phong_chon_mau_showroom_hai_tang(client, owner):
    file_id = _upload(client, owner, "mat-bang.png", _png_bytes(), ctype="image/png")
    body = _analyze(client, owner, {"file_id": file_id, "mock": "showroom"}).json()
    assert [f["name"] for f in body["plan"]["floors"]] == ["Tầng 1", "Tầng 2"]


def test_mo_phong_mau_khong_hop_le_bi_tu_choi(client, owner):
    file_id = _upload(client, owner, "mat-bang.png", _png_bytes(), ctype="image/png")
    assert _analyze(client, owner, {"file_id": file_id, "mock": "biet-thu"}).status_code == 422


def test_goi_that_tru_han_muc_va_dung_ket_qua(client, owner, live_ai, monkeypatch):
    file_id = _upload(client, owner, "mat-bang.png", _png_bytes(), ctype="image/png")
    rooms = [{"name": "Phòng khách", "area_m2": None,
              "polygon_px": [[100, 100], [500, 100], [500, 500], [100, 500]], "confidence": 0.9}]
    dims = [{"value_mm": 4000, "p1_px": [100, 90], "p2_px": [500, 90], "confidence": 0.9}]
    fake = live_ai([_answer(rooms=rooms, dims=dims)])

    response = _analyze(client, owner, {"file_id": file_id, "known_scale_mm_per_px": None})

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["source"] == "ai"
    assert body["ai_calls_remaining_today"] == 49
    assert len(fake.calls) == 1
    validate_plan(body["plan"])


def test_goi_that_dung_ti_le_nguoi_dung_nhap(client, owner, live_ai):
    file_id = _upload(client, owner, "mat-bang.png", _png_bytes(), ctype="image/png")
    rooms = [{"name": "Kho", "area_m2": 9.0, "center_px": [300, 300], "confidence": 0.9}]
    live_ai([_answer(rooms=rooms)])
    body = _analyze(client, owner, {"file_id": file_id, "known_scale_mm_per_px": 20.0}).json()
    assert body["scale"]["mm_per_px"] == 20.0
    assert body["scale"]["assumed"] is False


def test_het_han_muc_ai_bao_429_tieng_viet(client, owner, live_ai, monkeypatch):
    monkeypatch.setattr(get_settings(), "ai_calls_per_user_per_day", 1)
    file_id = _upload(client, owner, "mat-bang.png", _png_bytes(), ctype="image/png")
    live_ai([_answer(rooms=[{"name": "Kho", "area_m2": 9, "center_px": [1, 1], "confidence": 0.9}])])
    assert _analyze(client, owner, {"file_id": file_id}).status_code == 200

    response = _analyze(client, owner, {"file_id": file_id})

    assert response.status_code == 429
    assert "hết số lượt AI" in response.json()["detail"]


def test_model_khong_hop_le_bao_loi_va_goi_y_sonnet(client, owner, live_ai):
    file_id = _upload(client, owner, "mat-bang.png", _png_bytes(), ctype="image/png")
    live_ai([ApiError(404, "model claude-opus-5-5 not found")])

    response = _analyze(client, owner, {"file_id": file_id})

    assert response.status_code == 502
    assert "claude-sonnet-5-5" in response.json()["detail"]


def test_pdf_chay_that_render_trang_roi_goi_ai(client, owner, live_ai):
    buf = io.BytesIO()
    frames = [Image.new("RGB", (400, 300), (255, 255, 255)) for _ in range(2)]
    frames[0].save(buf, format="PDF", save_all=True, append_images=frames[1:])
    file_id = _upload(client, owner, "ban-ve.pdf", buf.getvalue(), ctype="application/pdf")
    rooms = [{"name": "Kho", "area_m2": 9, "center_px": [100, 100], "confidence": 0.9}]
    fake = live_ai([_answer(rooms=rooms)])

    response = _analyze(client, owner, {"file_id": file_id, "page": 2})

    assert response.status_code == 200, response.text
    assert response.json()["source"] == "ai"
    assert len(fake.calls) == 1


def test_pdf_trang_vuot_so_trang_bi_tu_choi(client, owner, live_ai):
    buf = io.BytesIO()
    Image.new("RGB", (200, 200), (255, 255, 255)).save(buf, format="PDF")
    file_id = _upload(client, owner, "mot-trang.pdf", buf.getvalue(), ctype="application/pdf")
    live_ai([])
    assert _analyze(client, owner, {"file_id": file_id, "page": 3}).status_code == 422


def test_file_khong_ton_tai_bi_404(client, owner):
    assert _analyze(client, owner, {"file_id": "0" * 32}).status_code == 404


def test_nguoi_khac_khong_phan_tich_duoc(client, owner):
    file_id = _upload(client, owner, "nha-o-1-tang.dxf", SAMPLE_DXF.read_bytes())
    login_as(client, "binh")
    assert _analyze(client, owner, {"file_id": file_id}).status_code == 404


def test_truong_la_bi_tu_choi(client, owner):
    file_id = "a" * 32
    assert _analyze(client, owner, {"file_id": file_id, "khong_co": 1}).status_code == 422


# ---------------------------------------------------------------- kiểm tra plan
def test_plan_mau_hop_le_va_chi_co_canh_bao_logic(client):
    login_as(client, "an")
    response = client.post("/api/plan/validate", json={"plan": load_sample_plan()}, headers=csrf(client))
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["valid"] is True
    assert body["errors"] == []


def test_plan_sai_schema_bi_bao_loi(client):
    login_as(client, "an")
    plan = load_sample_plan()
    plan["floors"][0]["rooms"][0]["area_m2"] = "nhieu"
    body = client.post("/api/plan/validate", json={"plan": plan}, headers=csrf(client)).json()
    assert body["valid"] is False
    assert body["errors"][0]["code"] == "schema"


def _mini_plan(rooms=None, walls=None, openings=None):
    plan = load_sample_plan()
    floor = plan["floors"][0]
    floor["rooms"] = rooms if rooms is not None else []
    floor["walls"] = walls if walls is not None else []
    floor["openings"] = openings if openings is not None else []
    floor["dimensions"] = []
    floor["stairs"] = []
    floor["risers"] = []
    floor["rack_candidates"] = []
    return plan


def _room(rid, poly, area, rtype="phong_ngu", name="Phòng ngủ"):
    return {"id": rid, "name": name, "type": rtype, "polygon": poly, "area_m2": area,
            "confidence": 0.9, "needs_confirmation": False, "assumed_fields": []}


def _wall(wid, p1, p2, t=200):
    return {"id": wid, "p1": p1, "p2": p2, "thickness_mm": t, "material": "gach", "confidence": 0.9,
            "needs_confirmation": False, "assumed_fields": []}


def test_phong_khong_co_tuong_do_bao_tuong_chua_khep(client):
    login_as(client, "an")
    plan = _mini_plan(
        rooms=[_room("R1", [[0, 0], [4000, 0], [4000, 4000], [0, 4000]], 16.0)],
        walls=[_wall("W1", [0, 0], [4000, 0])],
    )
    body = client.post("/api/plan/validate", json={"plan": plan}, headers=csrf(client)).json()
    assert "tuong_chua_khep" in {w["code"] for w in body["warnings"]}


def test_cua_nam_xa_tuong_bi_canh_bao(client):
    login_as(client, "an")
    plan = _mini_plan(
        walls=[_wall("W1", [0, 0], [4000, 0])],
        openings=[{"id": "O1", "kind": "cua_di", "wall_id": "W1", "center_mm": [2000, 2000],
                   "width_mm": 800, "role": "phu", "confidence": 0.9, "assumed_fields": []}],
    )
    body = client.post("/api/plan/validate", json={"plan": plan}, headers=csrf(client)).json()
    assert "cua_ngoai_tuong" in {w["code"] for w in body["warnings"]}


def test_cua_tham_chieu_tuong_khong_ton_tai_la_loi(client):
    login_as(client, "an")
    plan = _mini_plan(openings=[{"id": "O1", "kind": "cua_di", "wall_id": "KHONG", "center_mm": [0, 0],
                                 "width_mm": 800, "role": "phu", "confidence": 0.9, "assumed_fields": []}])
    body = client.post("/api/plan/validate", json={"plan": plan}, headers=csrf(client)).json()
    assert "cua_khong_co_tuong" in {w["code"] for w in body["warnings"]}


def test_dien_tich_lech_bi_canh_bao(client):
    login_as(client, "an")
    plan = _mini_plan(rooms=[_room("R1", [[0, 0], [4000, 0], [4000, 4000], [0, 4000]], 30.0)])
    body = client.post("/api/plan/validate", json={"plan": plan}, headers=csrf(client)).json()
    assert "dien_tich_lech" in {w["code"] for w in body["warnings"]}


def test_khong_dang_nhap_khong_kiem_tra_duoc(client):
    response = client.post("/api/plan/validate", json={"plan": {}}, headers={"Origin": "http://localhost"})
    assert response.status_code in (401, 403)
