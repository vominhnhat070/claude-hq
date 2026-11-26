"""Xuất Excel (openpyxl): sheet "Tổng hợp", "Chi tiết tuyến cáp", "Xếp thùng".

Công thức ghi trong ô, dùng hàm và dấu phân tách tiếng Anh (openpyxl). Tổng chiều dài tuyến:
  cột J = (đi ngang + lên/xuống + dự phòng) x (1 + hao hụt)        (đơn vị m)
  cột K = ROUNDUP(ROUND(J, 6), 1)                                  (làm tròn lên 0,1 m, khớp TIA của app)
Số liệu thiết bị và vật tư lấy từ kết quả tính của app (cabling.service). Không có Excel trên máy để tính lại:
kiểm tra công thức bằng bộ đánh giá nhỏ trong tests/xlsx_formula_eval.py.
"""

from __future__ import annotations

import io

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from app.cabling import bins as bins_mod
from app.cabling.bom import TIB_PER_TB
from app.export.model import ExportModel

SHEET_SUMMARY = "Tổng hợp"
SHEET_DETAIL = "Chi tiết tuyến cáp"
SHEET_BINS = "Xếp thùng"
DETAIL_HEADER_ROW = 4
DETAIL_FIRST_ROW = 5
SEC_FILL = PatternFill("solid", fgColor="DCE9F2")
HEAD_FILL = PatternFill("solid", fgColor="1F4E5F")
HEAD_FONT = Font(bold=True, color="FFFFFF")
THIN = Side(style="thin", color="A6A6A6")
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
WRAP = Alignment(wrap_text=True, vertical="top")
TYPE_LABEL = {"camera_dome": "Camera dome", "camera_body": "Camera thân", "ap": "AP wifi", "rack": "Tủ rack"}
DATE_FMT = "dd/mm/yyyy"
M_FMT = "#,##0.00"
INT_FMT = "#,##0"


def _style_header(ws: Worksheet, row: int, labels: list[str], start_col: int = 1) -> None:
    for offset, label in enumerate(labels):
        cell = ws.cell(row=row, column=start_col + offset, value=label)
        cell.fill = HEAD_FILL
        cell.font = HEAD_FONT
        cell.alignment = Alignment(wrap_text=True, vertical="center", horizontal="center")
        cell.border = BOX


def _section(ws: Worksheet, row: int, text: str, width: int = 4) -> None:
    for col in range(1, width + 1):
        ws.cell(row=row, column=col).fill = SEC_FILL
    cell = ws.cell(row=row, column=1, value=text)
    cell.font = Font(bold=True, size=12)


def _page_setup(ws: Worksheet, title_rows: str | None = None) -> None:
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_options.gridLines = False
    if title_rows:
        ws.print_title_rows = title_rows


def _widths(ws: Worksheet, widths: list[float]) -> None:
    for index, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(index)].width = width


def _write_detail(ws: Worksheet, model: ExportModel) -> tuple[int, int]:
    """Sheet chi tiết tuyến. Trả về (dòng đầu, dòng cuối) của dữ liệu tuyến."""
    ws.title = SHEET_DETAIL
    ws["A1"] = "CHI TIẾT TUYẾN CÁP CAT6 (hình sao về rack)"
    ws["A1"].font = Font(bold=True, size=13)
    ws["A2"] = ("Đơn vị: m. Cột J và K là công thức: sửa số ở cột F, G, H, I thì tổng tự tính lại. "
                "Cột K làm tròn lên 0,1 m, dùng cho tổng và TIA.")
    headers = ["STT", "Mã tuyến", "Mã thiết bị", "Thiết bị", "Tầng", "Đi ngang (m)", "Lên/xuống (m)",
               "Dự phòng (m)", "Hao hụt (%)", "Tổng sau hao hụt (m)", "Làm tròn lên 0,1 m (m)", "Thùng",
               "Trạng thái TIA"]
    _style_header(ws, DETAIL_HEADER_ROW, headers)
    row = DETAIL_FIRST_ROW
    for index, run in enumerate(model.runs, start=1):
        pct = float(run.get("waste_pct", 10.0)) / 100.0
        values = [
            index, run["id"], run.get("device_code", ""), TYPE_LABEL.get(run.get("device_type"), ""),
            model.floor_name(run.get("floor_id", "")),
            run["horizontal_mm"] / 1000.0, run["vertical_mm"] / 1000.0, run["slack_mm"] / 1000.0, pct,
            f"=(F{row}+G{row}+H{row})*(1+I{row})", f"=ROUNDUP(ROUND(J{row},6),1)",
            run.get("bin_id") or "—", run.get("tia_message", run["tia"]["message"]),
        ]
        for col, value in enumerate(values, start=1):
            cell = ws.cell(row=row, column=col, value=value)
            cell.border = BOX
            if col in (6, 7, 8, 10, 11):
                cell.number_format = M_FMT
            if col == 9:
                cell.number_format = "0%"
            if col == 13:
                cell.alignment = WRAP
        row += 1
    last = row - 1
    first = DETAIL_FIRST_ROW
    if last >= first:
        ws.cell(row=row, column=2, value="Tổng cộng").font = Font(bold=True)
        for col in ("F", "G", "H", "J", "K"):
            cell = ws[f"{col}{row}"]
            cell.value = f"=SUM({col}{first}:{col}{last})"
            cell.number_format = M_FMT
            cell.font = Font(bold=True)
            cell.border = BOX
    _widths(ws, [6, 16, 16, 14, 16, 12, 13, 12, 11, 15, 16, 10, 40])
    ws.freeze_panes = f"C{DETAIL_FIRST_ROW}"
    ws.auto_filter.ref = f"A{DETAIL_HEADER_ROW}:M{max(last, DETAIL_FIRST_ROW)}"
    _page_setup(ws, f"{DETAIL_HEADER_ROW}:{DETAIL_HEADER_ROW}")
    return first, last


def _write_bins(ws: Worksheet, model: ExportModel) -> None:
    ws.title = SHEET_BINS
    ws["A1"] = "XẾP THÙNG CÁP 305 m (mỗi tuyến cắt từ một thùng, không nối)"
    ws["A1"].font = Font(bold=True, size=13)
    ws["A2"] = "Bảng trái: từng tuyến trong thùng. Bảng phải: công thức tóm tắt từng thùng."
    _style_header(ws, DETAIL_HEADER_ROW, ["Thùng", "Mã tuyến", "Chiều dài (m)", "Bắt đầu tại (m)"])
    row = DETAIL_FIRST_ROW
    by_id = {r["id"]: r for r in model.runs}
    for b in model.result["bins"]:
        for item in b["runs"]:
            ws.cell(row=row, column=1, value=b["id"]).border = BOX
            ws.cell(row=row, column=2, value=item["run_id"]).border = BOX
            c = ws.cell(row=row, column=3, value=item["length_m"])
            c.number_format = M_FMT
            c.border = BOX
            offset = (by_id[item["run_id"]].get("bin") or {}).get("offset_m", 0.0)
            off = ws.cell(row=row, column=4, value=offset)
            off.number_format = M_FMT
            off.border = BOX
            row += 1
    last_run_row = row - 1
    _style_header(ws, DETAIL_HEADER_ROW, ["Thùng", "Số tuyến", "Đã dùng (m)", "Còn dư (m)"], start_col=7)
    summary_row = DETAIL_FIRST_ROW
    for b in model.result["bins"]:
        ws.cell(row=summary_row, column=7, value=b["id"]).border = BOX
        rng_a = f"$A${DETAIL_FIRST_ROW}:$A${max(last_run_row, DETAIL_FIRST_ROW)}"
        rng_c = f"$C${DETAIL_FIRST_ROW}:$C${max(last_run_row, DETAIL_FIRST_ROW)}"
        ws.cell(row=summary_row, column=8, value=f"=COUNTIF({rng_a},G{summary_row})").border = BOX
        used = ws.cell(row=summary_row, column=9, value=f"=SUMIF({rng_a},G{summary_row},{rng_c})")
        used.number_format = M_FMT
        used.border = BOX
        rem = ws.cell(row=summary_row, column=10,
                      value=f"={bins_mod.BIN_M:g}-I{summary_row}")
        rem.number_format = M_FMT
        rem.border = BOX
        summary_row += 1
    _widths(ws, [10, 18, 14, 16, 3, 3, 12, 11, 14, 14])
    ws.freeze_panes = f"A{DETAIL_FIRST_ROW}"
    _page_setup(ws, f"{DETAIL_HEADER_ROW}:{DETAIL_HEADER_ROW}")


def _kv(ws: Worksheet, row: int, label: str, value, unit: str = "", note: str = "",
        number_format: str | None = None) -> int:
    ws.cell(row=row, column=1, value=label).border = BOX
    cell = ws.cell(row=row, column=2, value=value)
    cell.border = BOX
    if number_format:
        cell.number_format = number_format
    ws.cell(row=row, column=3, value=unit).border = BOX
    note_cell = ws.cell(row=row, column=4, value=note)
    note_cell.border = BOX
    note_cell.alignment = WRAP
    return row + 1


def _write_summary(ws: Worksheet, model: ExportModel, detail_rows: tuple[int, int]) -> None:
    ws.title = SHEET_SUMMARY
    first, last = detail_rows
    rng_b = f"'{SHEET_DETAIL}'!B{first}:B{last}"
    rng_k = f"'{SHEET_DETAIL}'!K{first}:K{last}"
    summ = model.result["summary"]
    bom = model.result["bom"]
    ws["A1"] = "BÁO CÁO THIẾT KẾ ELV"
    ws["A1"].font = Font(bold=True, size=15)
    ws.merge_cells("A1:D1")
    info = [
        ("Dự án", model.project_name),
        ("Địa chỉ", model.address or "(chưa có trong mặt bằng)"),
        ("Người lập", model.author),
        ("Ngày lập", model.issued_on),
    ]
    row = 2
    for label, value in info:
        ws.cell(row=row, column=1, value=label).font = Font(bold=True)
        cell = ws.cell(row=row, column=2, value=value)
        if label == "Ngày lập":
            cell.number_format = DATE_FMT
            cell.alignment = Alignment(horizontal="left")
        row += 1

    row = 7
    _section(ws, row, "1. Số liệu chính")
    row += 1
    _style_header(ws, row, ["Hạng mục", "Giá trị", "Đơn vị", "Ghi chú"])
    row += 1
    row = _kv(ws, row, "Số camera", summ["cameras"], "cái", "Dome và thân")
    row = _kv(ws, row, "Số AP wifi", summ["aps"], "cái")
    row = _kv(ws, row, "Số tuyến cáp", f"=COUNTA({rng_b})", "tuyến",
              "Gồm tuyến không tìm được đường (0 m, xem cột M sheet chi tiết)", INT_FMT)
    row = _kv(ws, row, "Tổng chiều dài cáp", f"=SUM({rng_k})", "m",
              "Tổng cột K (sau hao hụt, làm tròn lên 0,1 m mỗi tuyến)", M_FMT)
    r_longest = row
    row = _kv(ws, row, "Tuyến dài nhất", f"=MAX({rng_k})", "m", "Tổng cột K", M_FMT)
    r_limit = row
    row = _kv(ws, row, "Giới hạn TIA-568 (kênh)", summ["limit_m"], "m", "Permanent link ước tính = tổng tuyến",
              M_FMT)
    row = _kv(ws, row, "Kết luận TIA", f'=IF(B{r_longest}>B{r_limit},"VƯỢT giới hạn","Đạt giới hạn")', "",
              "Xét trên tuyến dài nhất, theo tổng có hao hụt")
    row = _kv(ws, row, "Số thùng cáp 305 m", len(model.result["bins"]), "thùng")
    errors = model.result["tia"]["errors"]
    row = _kv(ws, row, "Lỗi cần xử lý trước khi thi công", len(errors), "mục",
              "; ".join(e["message"] for e in errors[:3]) if errors else "Không có")

    row += 1
    _section(ws, row, "2. Thiết bị, đầu ghi, lưu trữ, nguồn")
    row += 1
    _style_header(ws, row, ["Hạng mục", "Giá trị", "Đơn vị", "Ghi chú"])
    row += 1
    r_dome = row
    row = _kv(ws, row, "Camera dome", len(model.devices_of("camera_dome")), "cái")
    r_body = row
    row = _kv(ws, row, "Camera thân", len(model.devices_of("camera_body")), "cái")
    row = _kv(ws, row, "AP wifi", len(model.aps), "cái")
    nvr = bom["nvr"]
    row = _kv(ws, row, "NVR: số kênh cần", nvr["needed"], "kênh",
              f"{nvr['cameras']} camera x (1 + 20%), làm tròn lên bậc 4/8/16/32")
    row = _kv(ws, row, "NVR: số đầu ghi", nvr["units"], "đầu",
              f"{nvr['channels_per_unit']} kênh mỗi đầu")
    r_days = row
    days = bom["storage"]["days"]
    row = _kv(ws, row, "Số ngày lưu hình", days, "ngày", "Từ biểu mẫu đã lưu (hoặc giả định mặc định)")
    r_bit = row
    row = _kv(ws, row, "Bitrate mỗi camera", bom["storage"]["bitrate_mbps"], "Mbps", "Giả định, rules.json",
              "0.0")
    r_tb = row
    tb_formula = (f"=(B{r_dome}+B{r_body})*B{r_bit}*86400*B{r_days}/8/1000000")
    row = _kv(ws, row, "Dung lượng ghi hình (TB, thập phân)", tb_formula, "TB",
              "camera x Mbps x 86400 s x ngày / 8 / 1 000 000 (1 TB = 10^12 byte)", "#,##0.0000")
    row = _kv(ws, row, "Dung lượng ghi hình (TiB)", f"=B{r_tb}*{TIB_PER_TB:g}", "TiB",
              "TB thập phân x 0,9095 (đổi sang đơn vị hệ nhị phân)", "#,##0.0000")
    sto = bom["storage"]
    row = _kv(ws, row, "Ổ cứng cần", sto["disk_count"], "ổ",
              f"Ổ {sto['disk_tb']:g} TB, tối đa {sto['bays']} khay")
    sw = bom["switch"]
    row = _kv(ws, row, "Switch PoE", sw["count"], "cái", f"{sw['ports_each']} cổng mỗi cái")
    row = _kv(ws, row, "Công suất PoE (có dự phòng)", bom["poe"]["watts_with_spare"], "W",
              "Tổng theo loại thiết bị x (1 + dự phòng), rules.json", M_FMT)
    rack = bom["rack"]
    row = _kv(ws, row, "Tủ rack", f"{rack['cabinet_u'] or '?'}U", "tủ",
              f"Cần {rack['used_u']}U (NVR, switch, patch panel, nguồn, dự phòng)")

    row += 1
    _section(ws, row, "3. Cáp và phụ kiện")
    row += 1
    _style_header(ws, row, ["Hạng mục", "Giá trị", "Đơn vị", "Ghi chú"])
    row += 1
    row = _kv(ws, row, "Thùng Cat6 305 m", len(model.result["bins"]), "thùng", "Xếp giảm dần (first-fit)")
    row = _kv(ws, row, "Hạt RJ45", bom["rj45"], "hạt", "Tuyến x 2 đầu x (1 + 20%)")
    row = _kv(ws, row, "Dây nhảy (patch cord)", bom["patch_cords"], "dây", "2 dây mỗi tuyến")
    row = _kv(ws, row, "Ống PVC luồn cáp (cây 2,9 m)", bom["conduit"]["pipes"], "cây",
              f"{bom['conduit']['conduit_m']:.1f} m đi ống, có hao hụt")
    row = _kv(ws, row, "Kẹp ống", bom["conduit"]["clips"], "cái", "Mỗi 0,8 m")
    row = _kv(ws, row, "Hộp nối", bom["conduit"]["junction_boxes"], "hộp", "Mỗi 30 m đi ống")
    ruot = next((i for i in bom["items"] if i["code"] == "RUOT-GA"), None)
    if ruot:
        row = _kv(ws, row, "Ruột gà ngoài trời", ruot["qty"], "m", ruot["formula"])
    mang = next((i for i in bom["items"] if i["code"] == "MANG"), None)
    if mang:
        row = _kv(ws, row, "Máng cáp đoạn trục dày", mang["qty"], "m", mang["formula"])

    row += 1
    _section(ws, row, "4. Ghi chú và giả định")
    row += 1
    notes = [
        "Công thức tổng (sheet chi tiết): (đi ngang + lên/xuống + dự phòng) x (1 + hao hụt). "
        "Thứ tự cộng: đi ngang (đo trên polyline), lên/xuống (trần tới thiết bị, trần tới rack, chênh cao tầng), "
        "dự phòng (3 m tại rack + 0,5 m tại thiết bị).",
        "Hao hụt 10% áp lên TỔNG của ba thành phần, không áp lên từng phần. Làm tròn lên 0,1 m để khớp TIA.",
        "Tiêu chuẩn: TIA-568 (90 m cho channel/permanent link theo ước tính). TCVN 9207:2012 áp dụng cho nhà ở "
        "và công trình công cộng. TCVN 9208:2012 áp dụng cho công trình công nghiệp. Chưa xác minh điều khoản "
        "TCVN nào; cần đối chiếu trước khi thi công.",
        "Công suất PoE, dung lượng ổ, hao hụt và đường kính ống/máng là giả định trong rules.json, chưa đối chiếu "
        "catalogue thiết bị thật.",
    ]
    for text in notes:
        ws.cell(row=row, column=1, value=text).alignment = WRAP
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=4)
        ws.row_dimensions[row].height = 42
        row += 1
    for text in model.result["assumptions"]:
        ws.cell(row=row, column=1, value=f"Giả định của cáp: {text}").alignment = WRAP
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=4)
        ws.row_dimensions[row].height = 30
        row += 1
    for item in bom["items"]:
        if item["assumed"]:
            ws.cell(row=row, column=1,
                    value=f"Giả định (rules.json): {item['name']}, công thức: {item['formula']}").alignment = WRAP
            ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=4)
            ws.row_dimensions[row].height = 30
            row += 1
    _widths(ws, [44, 18, 12, 70])
    _page_setup(ws)
    ws.freeze_panes = "A7"


def build_xlsx(model: ExportModel) -> bytes:
    """Sinh file .xlsx (bytes). Không ghi file tạm ở đây (việc đó ở export/storage.py)."""
    wb = Workbook()
    summary = wb.active
    detail = wb.create_sheet(SHEET_DETAIL)
    bins = wb.create_sheet(SHEET_BINS)
    detail_rows = _write_detail(detail, model)
    _write_bins(bins, model)
    _write_summary(summary, model, detail_rows)
    wb.active = 0
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
