"""Ngân sách AI: tính theo số ô thực sự gọi, hoàn lượt khi lỗi upstream, deadline cả request,
giới hạn đồng thời mỗi người và toàn cục, retry thấp. Không gọi mạng: client Claude là đối tượng giả."""

from __future__ import annotations

import io
import time

import pytest
from PIL import Image
from sqlalchemy import select

import app.services.ai_quota as ai_quota
from app.analysis import vision
from app.analysis.vision import Tile, VisionError, analyze_tiles, build_tiles
from app.db import get_sessionmaker
from app.db_models import AiQuotaDaily, AiUsage
from app.errors import AppError
from app.services import ai_limits
from app.settings import get_settings
from tests.helpers import csrf, login_as
from tests.test_vision import ApiError, FakeClient, _answer


def _png_bytes(size) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, (255, 255, 255)).save(buf, format="PNG")
    return buf.getvalue()


def _project(client) -> int:
    response = client.post("/api/projects", json={"name": "Ngân sách AI"}, headers=csrf(client))
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _upload_png(client, project_id, size=(1000, 800)) -> str:
    response = client.post(
        f"/api/projects/{project_id}/upload",
        files={"file": ("mat-bang.png", _png_bytes(size), "image/png")},
        headers=csrf(client),
    )
    assert response.status_code == 201, response.text
    return response.json()["file_id"]


def _analyze(client, project_id, body):
    return client.post(f"/api/projects/{project_id}/analyze", json=body, headers=csrf(client))


@pytest.fixture
def ai_on(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "claude_api_key", "khoa-thu-nghiem")
    monkeypatch.setattr(settings, "elv_mock_ai", False)
    ai_limits.reset_for_tests()
    holder = {}

    def install(answers):
        fake = FakeClient(answers)
        holder["client"] = fake
        monkeypatch.setattr(vision, "make_client", lambda key: fake)
        return fake

    yield install
    ai_limits.reset_for_tests()


def _quota_used(user_id: int) -> int:
    with get_sessionmaker()() as db:
        row = db.scalar(select(AiQuotaDaily).where(AiQuotaDaily.user_id == user_id))
        return row.used if row else 0


# ---------------------------------------------------------------- tính theo ô thực gọi
def test_anh_lon_nhieu_o_bi_tinh_dung_so_o_da_gui(client, ai_on):
    user_id = login_as(client, "an_tinh")
    project = _project(client)
    file_id = _upload_png(client, project, size=(4000, 2000))  # nhiều ô: tổng quan + các ô cắt
    _, _, tiles = build_tiles(_saved_path(client, project, file_id))
    fake = ai_on([_answer() for _ in tiles])

    response = _analyze(client, project, {"file_id": file_id})

    assert response.status_code == 200, response.text
    assert len(fake.calls) == len(tiles) > 1
    assert _quota_used(user_id) == len(tiles)
    assert response.json()["ai_calls_remaining_today"] == get_settings().ai_calls_per_user_per_day - len(tiles)


def _saved_path(client, project, file_id):
    from app.services.uploads import uploads_dir

    return uploads_dir() / str(project) / f"{file_id}.png"


def test_ban_ve_mot_o_tinh_mot_luot(client, ai_on):
    user_id = login_as(client, "an_mot_o")
    project = _project(client)
    file_id = _upload_png(client, project)
    ai_on([_answer()])
    assert _analyze(client, project, {"file_id": file_id}).status_code == 200
    assert _quota_used(user_id) == 1


# ---------------------------------------------------------------- hoàn lượt khi lỗi upstream
def test_loi_upstream_hoan_luot_day_du(client, ai_on, monkeypatch):
    user_id = login_as(client, "an_hoan")
    project = _project(client)
    file_id = _upload_png(client, project)
    ai_on([ApiError(503, "unavailable")])

    response = _analyze(client, project, {"file_id": file_id})

    assert response.status_code == 502
    assert _quota_used(user_id) == 0


def test_mo_hinh_khong_hop_le_hoan_luot(client, ai_on):
    user_id = login_as(client, "an_model")
    project = _project(client)
    file_id = _upload_png(client, project)
    ai_on([ApiError(404, "model claude-opus-5-5 not found")])

    assert _analyze(client, project, {"file_id": file_id}).status_code == 502
    assert _quota_used(user_id) == 0


def test_loi_o_giua_chung_hoan_cac_o_chua_goi(client, ai_on):
    """Ảnh có 3 ô: ô 1 thành công, ô 2 lỗi upstream. Chỉ ô 1 được tính, ô 3 không gọi nên không tính."""
    user_id = login_as(client, "an_giua")
    project = _project(client)
    file_id = _upload_png(client, project, size=(4000, 2000))
    _, _, tiles = build_tiles(_saved_path(client, project, file_id))
    ai_on([_answer(), ApiError(500, "boom")] + [_answer()] * (len(tiles) - 2))

    assert _analyze(client, project, {"file_id": file_id}).status_code == 502
    assert _quota_used(user_id) == 1


def test_json_hong_van_bi_tinh_vi_model_da_tra_loi(client, ai_on):
    user_id = login_as(client, "an_json")
    project = _project(client)
    file_id = _upload_png(client, project)
    ai_on(["khong phai json {"])
    assert _analyze(client, project, {"file_id": file_id}).status_code == 502
    assert _quota_used(user_id) == 1


# ---------------------------------------------------------------- deadline và retry
def test_het_deadline_dung_truoc_khi_goi_o_tiep_theo(tmp_path):
    path = tmp_path / "lon.png"
    Image.new("RGB", (4000, 2000), (255, 255, 255)).save(path)
    fake = FakeClient([_answer()] * 50)
    with pytest.raises(VisionError) as info:
        vision.analyze_with_ai(path, fake, "m", None, deadline=time.monotonic() - 1)
    assert "vượt thời gian" in str(info.value)
    assert info.value.billed == 0
    assert fake.calls == []


def test_timeout_con_lai_duoc_truyen_cho_tung_lan_goi(tmp_path):
    path = tmp_path / "nho.png"
    Image.new("RGB", (300, 300), (255, 255, 255)).save(path)
    fake = FakeClient([_answer()])
    vision.analyze_with_ai(path, fake, "m", None, deadline=time.monotonic() + 60)
    timeout = fake.calls[0]["timeout"]
    assert 1 <= timeout <= 60


def test_client_thu_lai_it_lan():
    client = vision.make_client("khoa-gia")
    assert client.max_retries == 1
    assert client.timeout == 60.0


def test_analyze_tiles_tra_so_luot_da_tinh(tmp_path):
    tiles = [Tile(data_b64="", box=(0, 0, 10, 10), scale=1.0)] * 2
    result = analyze_tiles(10, 10, tiles, FakeClient([_answer(), _answer()]), "m", None)
    assert result["billed"] == 2


# ---------------------------------------------------------------- hạn mức: consume/refund
def test_hoan_luot_khong_vuot_qua_so_da_tru(client):
    user_id = login_as(client, "an_refund")
    with get_sessionmaker()() as db:
        row = ai_quota.consume(db, user_id, project_id=None, purpose="analyze_plan", units=3)
        row_id = row.id
        db.commit()
    with get_sessionmaker()() as db:
        row = db.get(AiUsage, row_id)
        ai_quota.refund(db, row, units=5)  # yêu cầu hoàn nhiều hơn đã trừ: chỉ hoàn phần đã trừ
        db.commit()
    assert _quota_used(user_id) == 0
    with get_sessionmaker()() as db:
        assert db.get(AiUsage, row_id).units == 0


def test_het_han_muc_khi_goi_nhieu_o_thi_tu_choi_truoc_khi_goi(client, ai_on, monkeypatch):
    login_as(client, "an_het")
    project = _project(client)
    file_id = _upload_png(client, project, size=(4000, 2000))
    _, _, tiles = build_tiles(_saved_path(client, project, file_id))
    monkeypatch.setattr(get_settings(), "ai_calls_per_user_per_day", len(tiles) - 1)
    fake = ai_on([_answer()] * len(tiles))

    response = _analyze(client, project, {"file_id": file_id})

    assert response.status_code == 429
    assert fake.calls == []  # không gọi model khi không đủ lượt


# ---------------------------------------------------------------- đồng thời
def test_mot_nguoi_chi_co_mot_phan_tich_ai_cung_luc():
    with ai_limits.ai_slot(7):
        with pytest.raises(AppError) as info:
            with ai_limits.ai_slot(7):
                pass
        assert info.value.status_code == 429
    with ai_limits.ai_slot(7):  # đã giải phóng
        pass


def test_toan_cuc_gioi_han_so_phan_tich_dong_thoi(monkeypatch):
    monkeypatch.setattr(get_settings(), "ai_max_concurrent", 1)
    ai_limits.reset_for_tests()
    with ai_limits.ai_slot(1):
        with pytest.raises(AppError) as info:
            with ai_limits.ai_slot(2):
                pass
        assert info.value.status_code == 429
    ai_limits.reset_for_tests()


def test_loi_ben_trong_van_giai_phong_cho(monkeypatch):
    ai_limits.reset_for_tests()
    with pytest.raises(RuntimeError):
        with ai_limits.ai_slot(9):
            raise RuntimeError("boom")
    with ai_limits.ai_slot(9):
        pass


def test_tra_ve_nguoi_dung_khong_lo_chi_tiet_upstream(client, ai_on):
    login_as(client, "an_khong_lo")
    project = _project(client)
    file_id = _upload_png(client, project)
    ai_on([ApiError(401, "invalid x-api-key sk-LO-RA")])
    body = _analyze(client, project, {"file_id": file_id}).json()
    assert "sk-LO-RA" not in body["detail"]
