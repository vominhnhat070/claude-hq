"""Xuất PDF A3 ngang: khổ trang, số trang, tiếng Việt có dấu trích lại đúng, font DejaVu được nhúng,
khung tên đủ thông tin, chọn tỉ lệ vừa khung, nhiều tầng mỗi tầng một trang."""

from __future__ import annotations

import pypdfium2 as pdfium
import pytest

from app.export import pdf as pdf_mod
from tests.export_helpers import model_of
from tests.helpers import load_sample_plan


def _pages(data: bytes):
    doc = pdfium.PdfDocument(data)
    return doc


def _text(doc) -> str:
    out = []
    for i in range(len(doc)):
        textpage = doc[i].get_textpage()
        out.append(textpage.get_text_range())
    return "\n".join(out)


def _norm(s: str) -> str:
    """Bỏ khoảng trắng thừa và dấu xuống dòng để so khớp chuỗi tiếng Việt sau khi trích văn bản."""
    return " ".join(s.split())


@pytest.fixture(scope="module")
def nha_o():
    model = model_of(author="Nguyễn Văn Kỹ thuật", address="12 Đường Lê Lợi, Quận 1")
    data = pdf_mod.build_pdf(model)
    return model, data, _pages(data)


@pytest.fixture(scope="module")
def showroom():
    plan = load_sample_plan("showroom-2-tang.plan.json")
    model = model_of(plan, name="Showroom mẫu")
    data = pdf_mod.build_pdf(model)
    return model, data, _pages(data)


def test_la_pdf_hop_le(nha_o):
    _, data, doc = nha_o
    assert data.startswith(b"%PDF-")
    assert len(doc) >= 1


def test_nha_mot_tang_toi_da_hai_trang(nha_o):
    _, _, doc = nha_o
    assert len(doc) <= 2


def test_kho_a3_ngang(nha_o):
    _, _, doc = nha_o
    w, h = doc[0].get_size()
    assert w == pytest.approx(1190.55, abs=0.6)
    assert h == pytest.approx(841.89, abs=0.6)
    assert w > h


def test_font_viet_duoc_nhung(nha_o):
    _, data, _ = nha_o
    assert b"DejaVuSans" in data
    assert b"/FontFile2" in data
    assert b"Helvetica" not in data or b"/FontFile" in data  # không dùng font ngoài không nhúng


def test_tieng_viet_co_dau_trich_lai_dung(nha_o):
    model, _, doc = nha_o
    text = _norm(_text(doc))
    for fl in model.floors:
        for room in fl["rooms"]:
            assert _norm(room["name"]) in text, room["name"]
    assert "Nguyễn Văn Kỹ thuật" in text
    assert "Nhà ở mẫu" in text
    assert "Hành lang" in text or "Phòng ngủ" in text


def test_khung_ten_co_day_du(nha_o):
    _, _, doc = nha_o
    text = _norm(_text(doc))
    for label in ("Dự án", "Địa chỉ", "Người lập", "Ngày", "Tỉ lệ", "Số tờ"):
        assert label in text, label
    assert "12 Đường Lê Lợi" in text
    assert "20/11/2026" in text
    assert "1:50" in text or "1:100" in text or "1:200" in text


def test_bang_tong_hop_va_canh_bao(nha_o):
    model, _, doc = nha_o
    text = _norm(_text(doc))
    assert "Tuyến dài nhất" in text
    assert "90 m" in text
    assert "Ổ cứng" in text or "ổ cứng" in text.lower()
    assert "TIA-568" in text
    assert "TCVN 9207:2012" in text and "TCVN 9208:2012" in text
    for item in model.result["bom"]["items"]:
        if item["assumed"]:
            assert _norm(item["name"]) in text, item["code"]


def test_ban_ve_thuc_su_co_tuyen_va_khong_trang(nha_o):
    _, _, doc = nha_o
    img = doc[0].render(scale=1.0).to_pil()
    colors = img.convert("RGB").getcolors(maxcolors=1_000_000) or []
    non_white = sum(c for c, rgb in colors if rgb != (255, 255, 255))
    assert non_white > 2000  # mặt bằng có nét vẽ, không trang trắng


def test_chon_ti_le_vua_khung():
    assert pdf_mod.choose_scale(12000, 10000) == 50
    assert pdf_mod.choose_scale(30000, 20000) == 100
    assert pdf_mod.choose_scale(60000, 30000) == 200
    assert pdf_mod.choose_scale(60000, 60000) == 500
    assert pdf_mod.choose_scale(500000, 300000) == 2000  # 1:1000 không vừa khung


def test_nhieu_tang_moi_tang_mot_trang(showroom):
    model, _, doc = showroom
    assert len(doc) >= len(model.floors) + 1
    text = _norm(_text(doc))
    for fl in model.floors:
        assert fl["name"].upper() in text or fl["name"] in text


def test_tuyen_va_tong_khop_app(nha_o):
    model, _, doc = nha_o
    text = _norm(_text(doc))
    longest = model.result["summary"]["longest_m"]
    assert f"{longest:.1f}".replace(".", ",") in text
    total = model.result["summary"]["total_cable_m"]
    assert f"{total:.1f}".replace(".", ",") in text


def test_co_so_trang_tren_khung(nha_o):
    _, _, doc = nha_o
    text = _norm(_text(doc))
    assert "Tờ 1/" in text
