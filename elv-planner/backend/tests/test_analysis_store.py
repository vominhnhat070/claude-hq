"""Bản vẽ mẫu không cần tải lên, phân tích được lưu trên máy chủ, xác nhận cảnh báo qua PUT.

Hợp đồng (xem ASSUMPTIONS.md mục 9):
- file_id mẫu nằm trong danh sách trắng: sample-nha-o-1-tang, sample-showroom-2-tang. Không nhận đường dẫn.
- Mỗi cảnh báo được máy chủ gán id w1, w2, ... khi lưu. PUT chỉ đổi confirmed_ids và mm_per_px.
- PUT analysis không tạo phiên bản mặt bằng mới.
"""

from __future__ import annotations

import io
from datetime import datetime, timezone

import pytest
from PIL import Image

from app.analysis import samples as sample_mod
from app.errors import AppError
from app.analysis.samples import SAMPLE_FILES, is_sample_file, render_sample_preview, sample_name
from app.services import analysis_store
from app.validation import validate_plan
from tests.helpers import ROOT, csrf, load_sample_plan, login_as

SAMPLE_DXF = ROOT / "samples" / "nha-o-1-tang.dxf"
NHA_O = "sample-nha-o-1-tang"
NOW = datetime(2026, 11, 20, 10, 0, tzinfo=timezone.utc)
SHOWROOM = "sample-showroom-2-tang"


def _project(client, name="Nhà mẫu") -> int:
    response = client.post("/api/projects", json={"name": name, "building_type": "nha_o"}, headers=csrf(client))
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _analyze(client, project_id, body):
    return client.post(f"/api/projects/{project_id}/analyze", json=body, headers=csrf(client))


def _put(client, project_id, body):
    return client.put(f"/api/projects/{project_id}", json=body, headers=csrf(client))


def _upload(client, project_id, name, data, ctype="application/octet-stream"):
    response = client.post(
        f"/api/projects/{project_id}/upload", files={"file": (name, data, ctype)}, headers=csrf(client)
    )
    assert response.status_code == 201, response.text
    return response.json()["file_id"]


@pytest.fixture
def owner(client):
    login_as(client, "an")
    return _project(client)


# ---------------------------------------------------------------- đơn vị thuần (không cần CSDL)


def test_danh_sach_trang_chi_gom_hai_ma_mau():
    assert set(SAMPLE_FILES) == {NHA_O, SHOWROOM}
    assert SAMPLE_FILES[NHA_O] == "nha-o-1-tang"
    assert SAMPLE_FILES[SHOWROOM] == "showroom-2-tang"


@pytest.mark.parametrize("bad", ["../../etc/passwd", "sample-nha-o-1-tang/../x", "NHA-O", "", "sample-khac"])
def test_ma_ngoai_danh_sach_khong_phai_mau(bad):
    assert not is_sample_file(bad)
    assert sample_name(bad) is None


def test_gan_id_canh_bao_theo_thu_tu_va_mac_dinh_chua_xac_nhan():
    result = {
        "source": "dxf",
        "scale": {"mm_per_px": 12.5, "assumed": False, "samples": 9, "spread": 0.1},
        "warnings": [
            {"code": "A", "message": "Một", "severity": "warning", "ref": None},
            {"code": "B", "message": "Hai", "severity": "info", "ref": "R1"},
        ],
    }
    stored = analysis_store.build_stored(result, "f" * 32, "ban.dxf", NOW)

    assert stored["source"] == "dxf"
    assert stored["mm_per_px"] == 12.5
    assert stored["scale_assumed"] is False
    assert [w["id"] for w in stored["warnings"]] == ["w1", "w2"]
    assert all(w["confirmed"] is False for w in stored["warnings"])
    assert stored["warnings"][1]["ref"] == "R1"


def test_xac_nhan_dat_dung_tap_id_va_khong_sua_ban_goc():
    stored = analysis_store.build_stored(
        {"source": "mock", "scale": {"mm_per_px": None, "assumed": True},
         "warnings": [{"code": "A", "message": "x", "severity": "warning", "ref": None}] * 3},
        "f" * 32, "m.dxf", NOW,
    )
    patched = analysis_store.apply_patch(stored, confirmed_ids=["w2"], mm_per_px=None)

    assert [w["confirmed"] for w in patched["warnings"]] == [False, True, False]
    # Đổi xác nhận không làm thay đổi bản gốc (bản sao sâu).
    assert [w["confirmed"] for w in stored["warnings"]] == [False, False, False]


def test_id_canh_bao_la_khong_ton_tai_bi_tu_choi():
    stored = analysis_store.build_stored(
        {"source": "mock", "scale": {}, "warnings": [{"code": "A", "message": "x", "severity": "info", "ref": None}]},
        "f" * 32, "m.dxf", NOW,
    )
    with pytest.raises(AppError) as info:
        analysis_store.apply_patch(stored, confirmed_ids=["w9"], mm_per_px=None)
    assert info.value.status_code == 422
    assert "không thuộc" in info.value.message


def test_anh_xem_truoc_mau_la_png_hop_le_va_co_noi_dung():
    png = render_sample_preview(NHA_O)
    image = Image.open(io.BytesIO(png))
    assert image.format == "PNG"
    assert image.size[0] > 100 and image.size[1] > 100
    colors = image.convert("RGB").getcolors(maxcolors=1_000_000)
    assert len(colors) > 2  # có nền, phòng và tường


# ---------------------------------------------------------------- API: mẫu không cần tải lên


def test_ma_mau_phan_tich_khong_can_tai_len(client, owner):
    response = _analyze(client, owner, {"file_id": NHA_O, "mock": True})

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["source"] == "mock"
    validate_plan(body["plan"])
    assert len(body["plan"]["floors"][0]["rooms"]) == len(load_sample_plan()["floors"][0]["rooms"])
    assert "mock_data" in {w["code"] for w in body["warnings"]}
    assert body["ai_calls_remaining_today"] == 50


def test_ma_mau_khong_tru_han_muc_ai_va_khong_can_khoa(client, owner, monkeypatch):
    from app.settings import get_settings

    monkeypatch.setattr(get_settings(), "claude_api_key", "khoa-gia")
    monkeypatch.setattr(get_settings(), "elv_mock_ai", False)
    before = _analyze(client, owner, {"file_id": SHOWROOM}).json()["ai_calls_remaining_today"]
    after = _analyze(client, owner, {"file_id": SHOWROOM}).json()["ai_calls_remaining_today"]
    assert before == after == 50


def test_ma_mau_showroom_co_hai_tang(client, owner):
    body = _analyze(client, owner, {"file_id": SHOWROOM, "mock": True}).json()
    assert [f["name"] for f in body["plan"]["floors"]] == ["Tầng 1", "Tầng 2"]


def test_ma_ngoai_danh_sach_tra_404(client, owner):
    response = _analyze(client, owner, {"file_id": "../../khong-co"})
    assert response.status_code == 404


def test_mock_bang_true_voi_tep_tai_len_chon_mau_tu_dong(client, owner):
    png = io.BytesIO()
    Image.new("RGB", (40, 30), (255, 255, 255)).save(png, format="PNG")
    file_id = _upload(client, owner, "mat-bang.png", png.getvalue(), ctype="image/png")
    body = _analyze(client, owner, {"file_id": file_id, "mock": True}).json()
    assert body["source"] == "mock"
    validate_plan(body["plan"])


def test_xem_truoc_ma_mau_tra_png_co_csp(client, owner):
    response = client.get(f"/api/projects/{owner}/files/{NHA_O}/preview")

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    assert "default-src 'none'" in response.headers["content-security-policy"]
    assert response.headers["x-content-type-options"] == "nosniff"


def test_xem_truoc_ma_la_bi_tu_choi(client, owner):
    response = client.get(f"/api/projects/{owner}/files/sample-khac/preview")
    assert response.status_code == 404


def test_nguoi_khac_khong_dung_duoc_ma_mau_cua_du_an_nguoi_khac(client, owner):
    login_as(client, "binh")
    assert _analyze(client, owner, {"file_id": NHA_O}).status_code == 404
    assert client.get(f"/api/projects/{owner}/files/{NHA_O}/preview").status_code == 404


# ---------------------------------------------------------------- API: lưu phân tích trên máy chủ


def test_phan_tich_thanh_cong_luu_vao_du_an(client, owner):
    _analyze(client, owner, {"file_id": NHA_O})

    detail = client.get(f"/api/projects/{owner}").json()

    analysis = detail["analysis"]
    assert analysis["file_id"] == NHA_O
    assert analysis["file_name"] == sample_mod.SAMPLE_LABELS[NHA_O]
    assert analysis["source"] == "mock"
    assert analysis["analyzed_at"]
    assert [w["id"] for w in analysis["warnings"]][:1] == ["w1"]
    assert all(w["confirmed"] is False for w in analysis["warnings"])


def test_du_an_chua_phan_tich_co_analysis_null(client, owner):
    assert client.get(f"/api/projects/{owner}").json()["analysis"] is None


def test_phan_tich_dxf_luu_nguon_va_ten_file(client, owner):
    file_id = _upload(client, owner, "nha-o-1-tang.dxf", SAMPLE_DXF.read_bytes())
    _analyze(client, owner, {"file_id": file_id})

    analysis = client.get(f"/api/projects/{owner}").json()["analysis"]

    assert analysis["source"] == "dxf"
    assert analysis["file_name"] == "nha-o-1-tang.dxf"
    assert analysis["scale_assumed"] is False


def test_phan_tich_loi_khong_ghi_de_phan_tich_cu(client, owner):
    _analyze(client, owner, {"file_id": NHA_O})
    before = client.get(f"/api/projects/{owner}").json()["analysis"]

    assert _analyze(client, owner, {"file_id": "../../khong-co"}).status_code == 404

    assert client.get(f"/api/projects/{owner}").json()["analysis"] == before


def test_xac_nhan_canh_bao_qua_put_va_tai_lai_van_con(client, owner):
    _analyze(client, owner, {"file_id": NHA_O})
    ids = [w["id"] for w in client.get(f"/api/projects/{owner}").json()["analysis"]["warnings"]]
    assert ids, "mẫu phải có ít nhất một cảnh báo"

    response = _put(client, owner, {"analysis": {"confirmed_ids": [ids[0]]}})

    assert response.status_code == 200, response.text
    again = client.get(f"/api/projects/{owner}").json()["analysis"]
    flags = {w["id"]: w["confirmed"] for w in again["warnings"]}
    assert flags[ids[0]] is True
    assert all(v is False for k, v in flags.items() if k != ids[0])


def test_xac_nhan_khong_tao_phien_ban_moi(client, owner):
    _analyze(client, owner, {"file_id": NHA_O})
    before = client.get(f"/api/projects/{owner}/versions").json()

    _put(client, owner, {"analysis": {"confirmed_ids": ["w1"]}})

    assert client.get(f"/api/projects/{owner}/versions").json() == before


def test_xac_nhan_id_la_bi_tu_choi_422(client, owner):
    _analyze(client, owner, {"file_id": NHA_O})
    response = _put(client, owner, {"analysis": {"confirmed_ids": ["w999"]}})
    assert response.status_code == 422
    assert "không thuộc" in response.json()["detail"]


def test_put_analysis_khi_chua_co_phan_tich_bi_tu_choi(client, owner):
    response = _put(client, owner, {"analysis": {"confirmed_ids": []}})
    assert response.status_code == 422
    assert "Chưa có kết quả phân tích" in response.json()["detail"]


def test_put_analysis_truong_la_bi_tu_choi(client, owner):
    _analyze(client, owner, {"file_id": NHA_O})
    response = _put(client, owner, {"analysis": {"confirmed_ids": [], "ten_la": 1}})
    assert response.status_code == 422


def test_cap_nhat_ti_le_do_tu_tay(client, owner):
    _analyze(client, owner, {"file_id": NHA_O})
    response = _put(client, owner, {"analysis": {"mm_per_px": 25.0}})
    assert response.status_code == 200, response.text
    assert client.get(f"/api/projects/{owner}").json()["analysis"]["mm_per_px"] == 25.0


def test_ti_le_do_khong_hop_le_bi_tu_choi(client, owner):
    _analyze(client, owner, {"file_id": NHA_O})
    assert _put(client, owner, {"analysis": {"mm_per_px": 0}}).status_code == 422


def test_xoa_file_tai_len_bo_phan_tich_dung_file_do(client, owner):
    file_id = _upload(client, owner, "nha-o-1-tang.dxf", SAMPLE_DXF.read_bytes())
    _analyze(client, owner, {"file_id": file_id})
    assert client.get(f"/api/projects/{owner}").json()["analysis"] is not None

    client.delete(f"/api/projects/{owner}/files", headers=csrf(client))

    assert client.get(f"/api/projects/{owner}").json()["analysis"] is None


def test_xoa_file_giu_phan_tich_mau(client, owner):
    _analyze(client, owner, {"file_id": NHA_O})
    client.delete(f"/api/projects/{owner}/files", headers=csrf(client))
    assert client.get(f"/api/projects/{owner}").json()["analysis"]["file_id"] == NHA_O


def test_ti_le_cua_mau_khop_anh_xem_truoc(client, owner):
    body = _analyze(client, owner, {"file_id": NHA_O}).json()
    assert body["scale"]["mm_per_px"] == sample_mod.MM_PER_PX
    assert body["scale"]["assumed"] is False
    stored = client.get(f"/api/projects/{owner}").json()["analysis"]
    assert stored["mm_per_px"] == sample_mod.MM_PER_PX
    image = Image.open(io.BytesIO(render_sample_preview(NHA_O)))
    plan_w = max(p[0] for w in load_sample_plan()["floors"][0]["walls"] for p in (w["p1"], w["p2"]))
    assert image.size[0] >= plan_w / sample_mod.MM_PER_PX
