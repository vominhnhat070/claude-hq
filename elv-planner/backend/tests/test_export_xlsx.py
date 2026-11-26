"""Xuất Excel: công thức đúng tham chiếu, tính lại bằng bộ đánh giá nhỏ, khớp số liệu app, định dạng in và tiếng Việt.

Lưu ý: không có Excel hay LibreOffice trên máy kiểm thử. Bộ đánh giá trong tests/xlsx_formula_eval.py chỉ tính
đúng tập công thức app sinh ra. Đây KHÔNG phải kiểm chứng bằng Excel thật.
"""

from __future__ import annotations

import io

import openpyxl
import pytest

from app.export import xlsx as xlsx_mod
from tests.export_helpers import model_of
from tests.xlsx_formula_eval import Evaluator

DETAIL = "Chi tiết tuyến cáp"
SUMMARY = "Tổng hợp"
BINS = "Xếp thùng"


@pytest.fixture(scope="module")
def built():
    model = model_of()
    data = xlsx_mod.build_xlsx(model)
    wb = openpyxl.load_workbook(io.BytesIO(data))  # công thức
    ev = Evaluator(wb, default_sheet=SUMMARY)
    return model, wb, ev


def _find_row(ws, label: str, col: int = 1) -> int:
    for row in range(1, ws.max_row + 1):
        value = ws.cell(row=row, column=col).value
        if isinstance(value, str) and value.strip().startswith(label):
            return row
    raise AssertionError(f"Không thấy dòng '{label}'")


def _detail_rows(wb) -> list[int]:
    """Các dòng dữ liệu của sheet chi tiết: cột A là STT (số nguyên), sau dòng tiêu đề 'STT'."""
    ws = wb[DETAIL]
    header = _find_row(ws, "STT", col=1)
    rows, r = [], header + 1
    while isinstance(ws.cell(row=r, column=1).value, int):
        rows.append(r)
        r += 1
    return rows


def test_ba_sheet_dung_ten_va_thu_tu(built):
    _, wb, _ = built
    assert wb.sheetnames == [SUMMARY, DETAIL, BINS]


def test_cong_thuc_tong_dung_nhu_brief(built):
    model, wb, _ = built
    ws = wb[DETAIL]
    rows = _detail_rows(wb)
    assert len(rows) == len(model.runs)
    for r in rows:
        assert ws[f"J{r}"].value == f"=(F{r}+G{r}+H{r})*(1+I{r})"
        assert ws[f"K{r}"].value == f"=ROUNDUP(ROUND(J{r},6),1)"


def test_tong_tung_tuyen_khop_app(built):
    model, wb, ev = built
    ws = wb[DETAIL]
    for r, run in zip(_detail_rows(wb), model.runs):
        assert ev.value(DETAIL, f"K{r}") == pytest.approx(run["total_m"], abs=1e-9), run["id"]
        assert ev.value(DETAIL, f"J{r}") == pytest.approx(run["total_mm"] / 1000.0, abs=1e-6)
        assert ws[f"B{r}"].value == run["id"]


def test_tong_cap_va_tuyen_dai_nhat_khop_app(built):
    model, wb, ev = built
    ws = wb[SUMMARY]
    total_row = _find_row(ws, "Tổng chiều dài cáp")
    longest_row = _find_row(ws, "Tuyến dài nhất")
    assert round(ev.value(SUMMARY, f"B{total_row}"), 1) == pytest.approx(model.result["summary"]["total_cable_m"])
    assert round(ev.value(SUMMARY, f"B{longest_row}"), 1) == pytest.approx(model.result["summary"]["longest_m"])
    assert ws[f"B{longest_row}"].value.startswith("=MAX(")
    verdict_row = _find_row(ws, "Kết luận TIA")
    assert ev.value(SUMMARY, f"B{verdict_row}") == "Đạt giới hạn"


def test_so_tuyen_va_so_camera_dung(built):
    model, wb, ev = built
    ws = wb[SUMMARY]
    row = _find_row(ws, "Số tuyến cáp")
    assert ev.value(SUMMARY, f"B{row}") == float(len(model.runs))
    dome = _find_row(ws, "Camera dome")
    assert ev.value(SUMMARY, f"B{dome}") == float(len(model.devices_of("camera_dome")))
    body = _find_row(ws, "Camera thân")
    assert ev.value(SUMMARY, f"B{body}") == float(len(model.devices_of("camera_body")))


def test_dung_luong_o_cung_cong_thuc_va_tib(built):
    model, wb, ev = built
    sto = model.result["bom"]["storage"]
    ws = wb[SUMMARY]
    tb_row = _find_row(ws, "Dung lượng ghi hình (TB")
    tib_row = _find_row(ws, "Dung lượng ghi hình (TiB")
    assert ws[f"B{tb_row}"].value.startswith("=")
    assert "86400" in ws[f"B{tb_row}"].value and "1000000" in ws[f"B{tb_row}"].value
    assert ev.value(SUMMARY, f"B{tb_row}") == pytest.approx(sto["tb"], rel=1e-6)
    assert ev.value(SUMMARY, f"B{tib_row}") == pytest.approx(sto["tb"] * 0.9095, rel=1e-6)
    assert "0.9095" in ws[f"B{tib_row}"].value


def test_bo_xep_thung_con_du_khop(built):
    model, wb, ev = built
    ws = wb[BINS]
    for b in model.result["bins"]:
        row = _find_row(ws, b["id"], col=7)  # bảng tóm tắt ở cột G
        used = ev.value(BINS, f"I{row}")
        remaining = ev.value(BINS, f"J{row}")
        assert used == pytest.approx(b["used_mm"] / 1000.0, abs=1e-6)
        assert remaining == pytest.approx(b["remaining_m"], abs=1e-6)
        assert ws[f"I{row}"].value.startswith("=SUMIF(")


def test_bao_hao_hut_va_tcvn_va_gia_dinh_duoc_liet_ke(built):
    model, wb, _ = built
    ws = wb[SUMMARY]
    texts = [str(c.value) for row in ws.iter_rows() for c in row if c.value is not None]
    joined = "\n".join(texts)
    assert "TCVN 9208:2012" in joined and "TCVN 9207:2012" in joined
    assert "10%" in joined or "10 %" in joined
    assert "(F+G+H)" in joined or "lên/xuống" in joined.lower()
    for item in model.result["bom"]["items"]:
        if item["assumed"]:
            assert item["name"] in joined, item["code"]


def test_dinh_dang_in_va_dong_bang(built):
    _, wb, _ = built
    ws = wb[DETAIL]
    assert ws.freeze_panes is not None
    assert int(ws.page_setup.paperSize) == int(ws.PAPERSIZE_A4) == 9  # A4
    assert ws.page_setup.orientation == "landscape"
    assert ws.print_title_rows is not None or ws.freeze_panes


def test_tieng_viet_co_dau_trong_o(built):
    _, wb, _ = built
    header = _find_row(wb[DETAIL], "STT", col=1)
    headers = [c.value for c in wb[DETAIL][header] if c.value]
    assert "Đi ngang (m)" in headers and "Lên/xuống (m)" in headers and "Hao hụt (%)" in headers
    assert wb[SUMMARY]["A1"].value.startswith("BÁO CÁO")


def test_gia_tri_so_co_dinh_dang_so(built):
    _, wb, _ = built
    ws = wb[DETAIL]
    r = _detail_rows(wb)[0]
    assert ws[f"F{r}"].number_format in ("0.00", "#,##0.00")
    assert ws[f"I{r}"].number_format == "0%"


def test_khong_co_gia_tri_nan_hay_none_o_cong_thuc(built):
    _, wb, ev = built
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for c in row:
                if isinstance(c.value, str) and c.value.startswith("="):
                    value = ev.value(ws.title, c.coordinate)
                    assert value is not None, (ws.title, c.coordinate)
                    if isinstance(value, float):
                        assert value == value, (ws.title, c.coordinate)  # không NaN
