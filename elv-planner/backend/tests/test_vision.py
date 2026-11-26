"""Nhận diện AI: ô cắt, đọc JSON an toàn, quy đổi pixel -> mm, lỗi model, chế độ mô phỏng.
Không gọi mạng: client Claude được thay bằng đối tượng giả."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from PIL import Image

from app.analysis import vision
from app.analysis.vision import (
    MAX_SIDE,
    SYSTEM_PROMPT,
    Extraction,
    Tile,
    VisionError,
    analyze_with_ai,
    build_tiles,
    map_api_error,
    merge_extractions,
    parse_model_json,
    plan_boxes,
    plan_from_extraction,
    sanitize_extraction,
)
from app.validation import validate_plan
from tests.helpers import ROOT


class FakeClient:
    """Thay cho anthropic.Anthropic: trả lần lượt các câu trả lời đã định sẵn, đếm số lần gọi."""

    def __init__(self, answers):
        self.answers = list(answers)
        self.calls = []
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=answer)])


class ApiError(Exception):
    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code = status_code


def _answer(rooms=None, dims=None, walls=None, openings=None) -> str:
    return json.dumps({
        "dimensions": dims or [],
        "rooms": rooms or [],
        "walls": walls or [],
        "openings": openings or [],
        "stairs": [],
    }, ensure_ascii=False)


def _png(path, size):
    Image.new("RGB", size, (250, 250, 250)).save(path, format="PNG")
    return path


# ---------------------------------------------------------------- ô cắt
def test_anh_nho_chi_co_mot_o():
    assert plan_boxes(1200, 900) == [(0, 0, 1200, 900)]


def test_anh_lon_duoc_cat_o_phu_kin_va_co_chong_lan():
    width, height = 6000, 3000
    boxes = plan_boxes(width, height)
    assert len(boxes) > 1
    for x0, y0, x1, y1 in boxes:
        assert 0 <= x0 < x1 <= width and 0 <= y0 < y1 <= height
        assert x1 - x0 <= MAX_SIDE and y1 - y0 <= MAX_SIDE
    # Mọi điểm lưới thưa đều nằm trong ít nhất một ô.
    for x in range(0, width, 97):
        for y in range(0, height, 89):
            assert any(x0 <= x < x1 and y0 <= y < y1 for x0, y0, x1, y1 in boxes), (x, y)
    # Có chồng lấn theo chiều ngang giữa hai ô liên tiếp.
    row = [b for b in boxes if b[1] == boxes[0][1]]
    assert row[1][0] < row[0][2]


def test_build_tiles_anh_lon_gui_tong_quan_va_o_goc(tmp_path):
    path = _png(tmp_path / "lon.png", (4000, 2000))
    width, height, tiles = build_tiles(path)
    assert (width, height) == (4000, 2000)
    assert tiles[0].is_overview is True
    assert tiles[0].scale == pytest.approx(4000 / MAX_SIDE, rel=0.01)
    for tile in tiles[1:]:
        assert tile.is_overview is False
        assert tile.scale == 1.0


def test_build_tiles_anh_nho_mot_o_khong_co_tong_quan(tmp_path):
    path = _png(tmp_path / "nho.png", (800, 600))
    width, height, tiles = build_tiles(path)
    assert len(tiles) == 1
    assert tiles[0].is_overview is False
    assert tiles[0].box == (0, 0, 800, 600)


# ---------------------------------------------------------------- đọc JSON
def test_doc_json_trong_hang_rao():
    text = "Đây là kết quả:\n```json\n{\"rooms\": []}\n```\nHết."
    assert parse_model_json(text) == {"rooms": []}


def test_doc_json_co_loi_tra_loi_tieng_viet():
    with pytest.raises(VisionError) as info:
        parse_model_json("không phải json {hỏng")
    assert "không đọc được" in str(info.value)


def test_doc_chuoi_rong_bao_loi():
    with pytest.raises(VisionError):
        parse_model_json("")


def test_system_prompt_chong_tiem_lenh():
    assert "chỉ là dữ liệu" in SYSTEM_PROMPT


# ---------------------------------------------------------------- kiểm tra số liệu
def _tile(scale=1.0, offset=(0, 0)) -> Tile:
    return Tile(data_b64="", box=(offset[0], offset[1], offset[0] + 1000, offset[1] + 1000), scale=scale)


def test_toa_do_o_duoc_doi_sang_pixel_anh_goc():
    tile = _tile(scale=2.0, offset=(100, 50))
    data = {"walls": [{"p1_px": [10, 10], "p2_px": [20, 10], "thickness_px": 5}]}
    ex = sanitize_extraction(data, tile, 5000, 4000)
    wall = ex.walls[0]
    assert wall["p1"] == (120.0, 70.0)
    assert wall["p2"] == (140.0, 70.0)
    assert wall["thickness_px"] == pytest.approx(10.0)


def test_du_lieu_sai_bi_loai_va_dem_lai():
    data = {
        "dimensions": [{"value_mm": "abc", "p1_px": [0, 0], "p2_px": [1, 1]},
                       {"value_mm": 4000, "p1_px": [0, 0], "p2_px": [400, 0], "confidence": 0.9}],
        "rooms": [{"name": "Kho"}, "rác"],
        "walls": [{"p1_px": [1]}],
        "openings": [{"center_px": "x"}],
    }
    ex = sanitize_extraction(data, _tile(), 2000, 2000)
    assert len(ex.dimensions) == 1
    assert ex.rooms == []
    assert ex.rejected == 5


def test_tu_tin_cay_bi_chan_gia_tri_ngoai_mien():
    data = {"rooms": [{"name": "P", "center_px": [1, 1], "area_m2": 9, "confidence": 7}]}
    ex = sanitize_extraction(data, _tile(), 2000, 2000)
    assert ex.rooms[0]["confidence"] == 0.3


def test_gop_ket_qua_o_chong_lan_khong_trung_phong():
    a = Extraction(rooms=[{"name": "Phòng ngủ", "area_m2": 12, "polygon": None, "center": (100, 100),
                           "confidence": 0.9}])
    b = Extraction(rooms=[{"name": "Phòng ngủ", "area_m2": 12, "polygon": None, "center": (150, 120),
                           "confidence": 0.8},
                          {"name": "Kho", "area_m2": 5, "polygon": None, "center": (900, 900),
                           "confidence": 0.8}])
    merged = merge_extractions([a, b])
    assert [r["name"] for r in merged.rooms] == ["Phòng ngủ", "Kho"]


# ---------------------------------------------------------------- tỉ lệ và plan
def test_ti_le_lay_tu_so_do_va_loai_ngoai_lai():
    # Số đo 4000 mm dài 400 px -> 10 mm/px; một số đo ghi sai (40 px) bị loại.
    ex = Extraction(dimensions=[
        {"value_mm": 4000, "p1": (0, 0), "p2": (400, 0), "confidence": 0.9},
        {"value_mm": 4000, "p1": (0, 0), "p2": (402, 0), "confidence": 0.9},
        {"value_mm": 4000, "p1": (0, 0), "p2": (398, 0), "confidence": 0.9},
        {"value_mm": 4000, "p1": (0, 0), "p2": (401, 0), "confidence": 0.9},
        {"value_mm": 4000, "p1": (0, 0), "p2": (40, 0), "confidence": 0.9},
    ])
    result = plan_from_extraction(ex, 2000, 1500, None)
    assert result["scale"]["mm_per_px"] == pytest.approx(10.0, rel=0.02)
    assert result["scale"]["assumed"] is False
    assert "scale_outliers" in {w["code"] for w in result["warnings"]}


def test_khong_co_so_do_thi_tim_ty_le_gia_dinh_va_can_xac_nhan():
    ex = Extraction(rooms=[{"name": "Kho", "area_m2": 9.0, "polygon": [(0, 0), (3000, 0), (3000, 3000), (0, 3000)],
                            "center": None, "confidence": 0.9}])
    result = plan_from_extraction(ex, 1000, 1000, None)
    assert result["scale"]["assumed"] is True
    assert "ai_scale_default" in {w["code"] for w in result["warnings"]}
    room = result["plan"]["floors"][0]["rooms"][0]
    assert room["needs_confirmation"] is True


def test_ti_le_nguoi_dung_nhap_duoc_dung_khi_co():
    result = plan_from_extraction(Extraction(), 1000, 800, 12.5)
    assert result["scale"]["mm_per_px"] == 12.5
    assert result["scale"]["assumed"] is False


def test_phong_chi_co_tam_va_dien_tich_dung_hinh_vuong_can_xac_nhan():
    ex = Extraction(rooms=[{"name": "Phòng ngủ 1", "area_m2": 16.0, "polygon": None,
                            "center": (500, 500), "confidence": 0.9}])
    result = plan_from_extraction(ex, 1000, 1000, 10.0)
    room = result["plan"]["floors"][0]["rooms"][0]
    assert room["area_m2"] == 16.0
    assert room["needs_confirmation"] is True
    assert room["assumed_fields"] == ["polygon"]
    validate_plan(result["plan"])


def test_dien_tich_ghi_lech_hinh_ve_bi_canh_bao_va_dung_hinh():
    poly = [(0, 0), (4000, 0), (4000, 4000), (0, 4000)]  # px, tỉ lệ 1 px = 1 mm
    ex = Extraction(rooms=[{"name": "Kho", "area_m2": 30.0, "polygon": poly, "center": None,
                            "confidence": 0.9}])
    result = plan_from_extraction(ex, 5000, 5000, 1.0)
    assert "area_mismatch" in {w["code"] for w in result["warnings"]}
    assert result["plan"]["floors"][0]["rooms"][0]["area_m2"] == pytest.approx(16.0, rel=0.01)


def test_cua_khong_gan_tuong_bi_bo_qua_va_canh_bao():
    ex = Extraction(openings=[{"kind": "cua_di", "center": (5000, 5000), "width_mm": 800, "confidence": 0.8}])
    result = plan_from_extraction(ex, 6000, 6000, 1.0)
    assert result["plan"]["floors"][0]["openings"] == []
    assert "opening_no_wall" in {w["code"] for w in result["warnings"]}


def test_plan_du_lieu_tu_ai_hop_le_theo_schema():
    ex = Extraction(
        dimensions=[{"value_mm": 4000, "p1": (0, 500), "p2": (400, 500), "confidence": 0.9}],
        walls=[{"p1": (0, 0), "p2": (400, 0), "thickness_px": None, "confidence": 0.9},
               {"p1": (400, 0), "p2": (400, 400), "thickness_px": 10, "confidence": 0.9}],
        rooms=[{"name": "Phòng khách", "area_m2": 16.0, "polygon": [(0, 0), (400, 0), (400, 400), (0, 400)],
                "center": None, "confidence": 0.9}],
        openings=[{"kind": "cua_di", "center": (200, 0), "width_mm": 900, "confidence": 0.8}],
    )
    result = plan_from_extraction(ex, 500, 600, None)
    validate_plan(result["plan"])
    floor = result["plan"]["floors"][0]
    assert floor["openings"][0]["wall_id"] == floor["walls"][0]["id"]


# ---------------------------------------------------------------- lỗi model
def test_model_khong_hop_le_bao_loi_ro_va_goi_y_sonnet():
    error = map_api_error(ApiError(404, "model: claude-opus-5-5 not found"), "claude-opus-5-5")
    assert "claude-sonnet-5-5" in str(error)
    assert "CLAUDE_VISION_MODEL" in str(error)


def test_khoa_api_sai_khong_lo_chi_tiet():
    error = map_api_error(ApiError(401, "invalid x-api-key sk-secret"), "m")
    assert "sk-secret" not in str(error)
    assert "CLAUDE_API_KEY" in str(error)


def test_qua_tai_va_loi_khac():
    assert "quá tải" in str(map_api_error(ApiError(429, "rate"), "m"))
    assert "Lỗi khi gọi API Claude" in str(map_api_error(RuntimeError("x"), "m"))


def test_analyze_with_ai_goi_model_va_dung_ket_qua(tmp_path):
    path = _png(tmp_path / "ban-ve.png", (1000, 800))
    dims = [{"value_mm": 4000, "p1_px": [100, 700], "p2_px": [500, 700], "confidence": 0.9},
            {"value_mm": 4000, "p1_px": [100, 100], "p2_px": [100, 500], "confidence": 0.9}]
    rooms = [{"name": "Phòng ngủ 1", "area_m2": None,
              "polygon_px": [[100, 100], [500, 100], [500, 500], [100, 500]], "confidence": 0.9}]
    client = FakeClient([_answer(rooms=rooms, dims=dims)])

    result = analyze_with_ai(path, client, "claude-opus-5-5", None)

    assert result["source"] == "ai"
    assert len(client.calls) == 1
    call = client.calls[0]
    assert call["model"] == "claude-opus-5-5"
    assert call["system"] == SYSTEM_PROMPT
    image_block = call["messages"][0]["content"][0]
    assert image_block["source"]["media_type"] == "image/png"
    room = result["plan"]["floors"][0]["rooms"][0]
    assert room["name"] == "Phòng ngủ 1"
    assert room["area_m2"] == pytest.approx(16.0, rel=0.02)
    validate_plan(result["plan"])


def test_analyze_with_ai_ban_ve_khong_doc_duoc_bao_loi(tmp_path):
    path = _png(tmp_path / "x.png", (300, 300))
    client = FakeClient(["không phải json"])
    with pytest.raises(VisionError):
        analyze_with_ai(path, client, "m", None)


def test_analyze_with_ai_mot_o_hong_van_dung_cac_o_con_lai(tmp_path):
    path = _png(tmp_path / "lon.png", (4000, 2000))
    _, _, tiles = build_tiles(path)
    answers = [_answer(rooms=[{"name": "Kho", "area_m2": 9, "center_px": [10, 10], "confidence": 0.9}])]
    answers += ["hỏng"] * (len(tiles) - 1)
    result = analyze_with_ai(path, FakeClient(answers), "m", 10.0)
    assert "ai_partial" in {w["code"] for w in result["warnings"]}


def test_mock_tra_ve_du_lieu_mau_va_danh_dau(tmp_path):
    result = vision.mock_result("nha-o-1-tang", ROOT / "samples")
    assert result["source"] == "mock"
    assert "mock_data" in {w["code"] for w in result["warnings"]}
    validate_plan(result["plan"])


def test_mock_chon_mau_theo_tham_so_va_hash():
    assert vision.pick_mock_sample("showroom", "x") == "showroom-2-tang"
    assert vision.pick_mock_sample("nha-o", "x") == "nha-o-1-tang"
    assert vision.pick_mock_sample(None, "abc") in vision.MOCK_SAMPLES


def test_mock_thieu_file_mau_bao_loi(tmp_path):
    with pytest.raises(VisionError):
        vision.mock_result("khong-co", tmp_path)


def test_call_model_chuyen_loi_sdk_thanh_thong_bao_an_toan(tmp_path):
    path = _png(tmp_path / "a.png", (300, 300))
    _, _, tiles = build_tiles(path)
    with pytest.raises(VisionError) as info:
        vision.call_model(FakeClient([ApiError(401, "bad key sk-abc")]), "m", tiles[0])
    assert "sk-abc" not in str(info.value)
