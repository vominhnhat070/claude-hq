"""Kiểm tra công thức trong file Excel xuất ra (nhà ở, showroom). Không có Excel hay LibreOffice trên máy.

Công thức được tính lại bằng tests/xlsx_formula_eval.py (bộ đánh giá nhỏ, chỉ hỗ trợ các hàm app sinh ra).
Kiểm tra:
- mọi công thức tham chiếu đúng dòng, đúng sheet, đúng vùng; không có #REF!, #NAME?, #DIV/0!, #VALUE!;
- sửa một số nhập thì tổng và tuyến dài nhất tự tính lại đúng;
- ô nhập và ô công thức phân biệt được (cột F, G, H, I là số nhập; J, K và các ô tổng là công thức);
- tên sheet tiếng Việt có dấu đúng (NFC), đúng giới hạn 31 ký tự của Excel;
- in A4 ngang, lặp tiêu đề bảng;
- mọi giá trị giả định (assumed) có ghi chú trong sheet Tổng hợp.
"""

from __future__ import annotations

import io
import re
import unicodedata

import pytest
from openpyxl import load_workbook

from app.export.xlsx import build_xlsx
from tests.export_helpers import model_of
from tests.helpers import load_sample_plan
from tests.xlsx_formula_eval import Evaluator

NHA, SHOW = "nha-o-1-tang.plan.json", "showroom-2-tang.plan.json"
SHEET_SUM, SHEET_DET, SHEET_BIN = "Tổng hợp", "Chi tiết tuyến cáp", "Xếp thùng"
EXPECTED_SHEETS = [SHEET_SUM, SHEET_DET, SHEET_BIN]
FIRST_ROW = 5
ERRORS = ("#REF!", "#NAME?", "#DIV/0!", "#VALUE!", "#N/A", "#NUM!", "#NULL!")
REF = re.compile(r"(?:'([^']+)'!)?\$?([A-Z]{1,3})\$?(\d+)")


def _book(name: str):
    plan = load_sample_plan(name)
    data = build_xlsx(model_of(plan))
    return load_workbook(io.BytesIO(data)), plan


def _formula_cells(wb):
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for cell in row:
                if isinstance(cell.value, str) and cell.value.startswith("="):
                    yield ws.title, cell.coordinate, cell.value


def _last_detail_row(wb) -> int:
    ws = wb[SHEET_DET]
    row = FIRST_ROW
    while ws.cell(row + 1, 2).value and str(ws.cell(row + 1, 2).value).startswith("RUN-"):
        row += 1
    return row


# --- Sheet, định dạng in, tiêu đề ----------------------------------------------------------------------------

@pytest.mark.parametrize("name", [NHA, SHOW])
def test_ten_sheet_tieng_viet_dung_dau_va_trong_gioi_han(name):
    wb, _ = _book(name)
    assert wb.sheetnames == EXPECTED_SHEETS
    for title in wb.sheetnames:
        assert unicodedata.normalize("NFC", title) == title
        assert len(title) <= 31


@pytest.mark.parametrize("name", [NHA, SHOW])
def test_in_a4_ngang_co_vua_chieu_rong(name):
    wb, _ = _book(name)
    for ws in wb.worksheets:
        assert str(ws.page_setup.paperSize) == "9", ws.title  # A4
        assert ws.page_setup.orientation == "landscape", ws.title
        assert ws.sheet_properties.pageSetUpPr.fitToPage is True, ws.title
        assert ws.page_setup.fitToWidth == 1, ws.title
    assert wb[SHEET_DET].print_title_rows in ("4:4", "$4:$4")
    assert wb[SHEET_BIN].print_title_rows in ("4:4", "$4:$4")


# --- Tham chiếu và lỗi ---------------------------------------------------------------------------------------

@pytest.mark.parametrize("name", [NHA, SHOW])
def test_cong_thuc_tuyen_tham_chieu_dung_dong(name):
    wb, _ = _book(name)
    last = _last_detail_row(wb)
    ws = wb[SHEET_DET]
    for row in range(FIRST_ROW, last + 1):
        assert ws[f"J{row}"].value == f"=(F{row}+G{row}+H{row})*(1+I{row})"
        assert ws[f"K{row}"].value == f"=ROUNDUP(ROUND(J{row},6),1)"


@pytest.mark.parametrize("name", [NHA, SHOW])
def test_cong_thuc_tong_va_tong_hop_tham_chieu_dung_vung(name):
    wb, _ = _book(name)
    last = _last_detail_row(wb)
    ws = wb[SHEET_DET]
    total_row = last + 1
    assert ws.cell(total_row, 2).value == "Tổng cộng"
    for col in ("F", "G", "H", "J", "K"):
        assert ws[f"{col}{total_row}"].value == f"=SUM({col}{FIRST_ROW}:{col}{last})"
    sm = wb[SHEET_SUM]
    formulas = {str(sm.cell(r, 1).value): sm.cell(r, 2).value for r in range(1, sm.max_row + 1)}
    assert formulas["Tổng chiều dài cáp"] == f"=SUM('{SHEET_DET}'!K{FIRST_ROW}:K{last})"
    assert formulas["Tuyến dài nhất"] == f"=MAX('{SHEET_DET}'!K{FIRST_ROW}:K{last})"
    assert formulas["Số tuyến cáp"] == f"=COUNTA('{SHEET_DET}'!B{FIRST_ROW}:B{last})"


@pytest.mark.parametrize("name", [NHA, SHOW])
def test_khong_co_loi_va_moi_tham_chieu_co_sheet_hop_le(name):
    wb, _ = _book(name)
    ev = Evaluator(wb, SHEET_SUM)
    count = 0
    for sheet, coord, formula in _formula_cells(wb):
        count += 1
        assert not any(err in formula for err in ERRORS), f"{sheet}!{coord}: {formula}"
        for m in REF.finditer(formula):
            target = m.group(1) or sheet
            assert target in wb.sheetnames, f"{sheet}!{coord} trỏ tới sheet không có: {target}"
        value = ev.value(sheet, coord)
        assert value is not None, f"{sheet}!{coord} không tính được"
        assert not (isinstance(value, str) and value.startswith("#")), f"{sheet}!{coord} = {value}"
    assert count >= 30  # 2 x số tuyến + dòng tổng + các ô tổng hợp và thùng


@pytest.mark.parametrize("name", [NHA, SHOW])
def test_o_nhap_va_o_cong_thuc_phan_biet_ro(name):
    """F, G, H, I là số nhập (không có công thức). J, K và dòng tổng là công thức."""
    wb, _ = _book(name)
    last = _last_detail_row(wb)
    ws = wb[SHEET_DET]
    for row in range(FIRST_ROW, last + 1):
        for col in "FGHI":
            value = ws[f"{col}{row}"].value
            assert isinstance(value, (int, float)) and not isinstance(value, bool), f"{col}{row}"
        for col in "JK":
            assert str(ws[f"{col}{row}"].value).startswith("="), f"{col}{row}"
    note = str(ws["A2"].value)
    assert "công thức" in note and "F, G, H, I" in note


def test_sua_so_nhap_thi_tong_va_tuyen_dai_nhat_tu_tinh_lai():
    wb, _ = _book(NHA)
    ev = Evaluator(wb, SHEET_SUM)
    sm = wb[SHEET_SUM]
    row_total = next(r for r in range(1, sm.max_row + 1) if sm.cell(r, 1).value == "Tổng chiều dài cáp")
    row_longest = next(r for r in range(1, sm.max_row + 1) if sm.cell(r, 1).value == "Tuyến dài nhất")
    before_total = ev.value(SHEET_SUM, f"B{row_total}")
    before_longest = ev.value(SHEET_SUM, f"B{row_longest}")
    det = wb[SHEET_DET]
    k5_before = ev.value(SHEET_DET, "K5")
    det["G5"] = det["G5"].value + 10.0  # thêm 10 m đứng cho tuyến đầu tiên
    ev2 = Evaluator(wb, SHEET_SUM)
    k5_after = ev2.value(SHEET_DET, "K5")
    # (F + G + H) x 1,1 làm tròn lên 0,1 m: tăng 10 m đứng thì tăng đúng 11 m, không ít hơn.
    assert k5_after == pytest.approx(k5_before + 11.0, abs=1e-6)
    after_total = ev2.value(SHEET_SUM, f"B{row_total}")
    assert after_total == pytest.approx(before_total + 11.0, abs=1e-6)
    assert ev2.value(SHEET_SUM, f"B{row_longest}") >= before_longest


def test_sua_so_nhap_lam_vuot_90m_thi_ket_luan_tia_doi():
    wb, _ = _book(NHA)
    sm = wb[SHEET_SUM]
    row_k = next(r for r in range(1, sm.max_row + 1) if sm.cell(r, 1).value == "Kết luận TIA")
    assert Evaluator(wb, SHEET_SUM).value(SHEET_SUM, f"B{row_k}") == "Đạt giới hạn"
    det = wb[SHEET_DET]
    det["G5"] = det["G5"].value + 80.0
    assert Evaluator(wb, SHEET_SUM).value(SHEET_SUM, f"B{row_k}") == "VƯỢT giới hạn"


# --- Giả định và ghi chú ---------------------------------------------------------------------------------------

@pytest.mark.parametrize("name", [NHA, SHOW])
def test_moi_gia_tri_gia_dinh_duoc_liet_ke_trong_ghi_chu(name):
    plan = load_sample_plan(name)
    model = model_of(plan)
    wb = load_workbook(io.BytesIO(build_xlsx(model)))
    sm = wb[SHEET_SUM]
    text = "\n".join(str(sm.cell(r, c).value) for r in range(1, sm.max_row + 1) for c in (1, 4) if sm.cell(r, c).value)
    for item in model.result["bom"]["items"]:
        if item["assumed"]:
            assert item["name"] in text, f"thiếu ghi chú giả định: {item['name']}"
    for line in model.result["assumptions"]:
        assert line in text, f"thiếu ghi chú giả định của cáp: {line[:40]}"
    assert "giả định" in text.lower()


@pytest.mark.xfail(strict=True, reason="xlsx.py ghi nhầm 'Giả định' cho bitrate (rules.json: assumed=false, "
                                       "nguồn Yêu cầu dự án). Khi agent export sửa, XPASS sẽ báo bỏ dấu xfail.")
def test_ghi_chu_bitrate_khop_rules():
    wb, _ = _book(NHA)
    sm = wb[SHEET_SUM]
    row = next(r for r in range(1, sm.max_row + 1) if sm.cell(r, 1).value == "Bitrate mỗi camera")
    assert "Giả định" not in str(sm.cell(row, 4).value)


@pytest.mark.parametrize("name", [NHA, SHOW])
def test_ngay_lap_la_ngay_that_va_co_dinh_dang(name):
    wb, _ = _book(name)
    sm = wb[SHEET_SUM]
    row = next(r for r in range(1, sm.max_row + 1) if sm.cell(r, 1).value == "Ngày lập")
    assert sm.cell(row, 2).number_format == "dd/mm/yyyy"
    assert hasattr(sm.cell(row, 2).value, "year")
