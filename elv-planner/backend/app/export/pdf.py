"""Xuất PDF A3 ngang (reportlab, vector). Mỗi tầng một trang mặt bằng, sau đó là các trang bảng số liệu.

Khung tên ở chân mỗi trang: dự án, địa chỉ, người lập, ngày, tầng, tỉ lệ, số tờ, đơn vị.
Tỉ lệ in chọn tự động: mẫu số nhỏ nhất trong SCALES để mặt bằng vừa khung (ghi vào khung tên).
Font: DejaVu Sans (Bitstream Vera / DejaVu, giấy phép tự do), nhúng dạng subset, đủ tiếng Việt.
"""

from __future__ import annotations

import io
import math
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib.pagesizes import A3, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.colors import Color, HexColor, black, white
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import Flowable, PageBreak, Paragraph, SimpleDocTemplate, Table, TableStyle

from app.design import geometry as g
from app.export.model import ExportModel
from app.export.plan_geom import clean, openings_gaps, split_by_floor, wall_rect, wall_segments

FONT_DIR = Path(__file__).resolve().parents[1] / "assets" / "fonts"
FONT = "DejaVuSans"
FONT_BOLD = "DejaVuSans-Bold"
_REGISTERED = False

MM = 72.0 / 25.4
PAGE_W, PAGE_H = landscape(A3)  # 1190.55 x 841.89 pt
MARGIN_LR = 12 * MM
MARGIN_TOP = 12 * MM
MARGIN_BOTTOM = 56 * MM  # chừa chân trang cho khung tên và chú giải
FRAME_W = PAGE_W - 2 * MARGIN_LR
FRAME_H = PAGE_H - MARGIN_TOP - MARGIN_BOTTOM
PLAN_W_MM = FRAME_W / MM - 20.0
PLAN_H_MM = FRAME_H / MM - 16.0
SCALES = (50, 100, 200, 500, 1000, 2000, 5000)
SCALE_NOTE = "Tỉ lệ in chọn tự động: mẫu số nhỏ nhất trong 50, 100, 200, 500, 1000, 2000, 5000 để mặt bằng vừa khung."

COLOR_CAM = HexColor("#C62828")
COLOR_WIFI = HexColor("#1565C0")
COLOR_RACK = HexColor("#6A1B9A")
COLOR_FOV = HexColor("#E65100")
COLOR_WALL = Color(0.80, 0.80, 0.80)
DOOR_FALLBACK = 800.0
TIA_LABEL = {
    "dat_chuan": "Đạt 90 m",
    "canh_bao": "Gần 90 m (cảnh báo)",
    "vuot_90m": "Vượt 90 m",
    "khong_co_duong": "Không tìm được đường",
    "loi_khac": "Lỗi (ống, máng, thùng)",
}


def register_fonts() -> None:
    """Đăng ký DejaVu Sans một lần cho cả tiến trình."""
    global _REGISTERED
    if _REGISTERED:
        return
    pdfmetrics.registerFont(TTFont(FONT, str(FONT_DIR / "DejaVuSans.ttf")))
    pdfmetrics.registerFont(TTFont(FONT_BOLD, str(FONT_DIR / "DejaVuSans-Bold.ttf")))
    _REGISTERED = True


register_fonts()


def choose_scale(width_mm: float, height_mm: float, avail_w_mm: float = PLAN_W_MM,
                 avail_h_mm: float = PLAN_H_MM) -> int:
    """Mẫu số tỉ lệ nhỏ nhất trong SCALES mà bản vẽ vừa khung. Nếu không có, làm tròn lên bội 100."""
    for denom in SCALES:
        if width_mm / denom <= avail_w_mm and height_mm / denom <= avail_h_mm:
            return denom
    needed = max(width_mm / avail_w_mm, height_mm / avail_h_mm)
    return int(math.ceil(needed / 100.0) * 100)


def vn(value: float, digits: int = 1) -> str:
    """Số theo kiểu Việt Nam: dấu phẩy thập phân, không ngăn nghìn."""
    return f"{value:.{digits}f}".replace(".", ",")


def _fit_text(text: str, font: str, size: float, max_w: float) -> tuple[str, float]:
    """Thu nhỏ cỡ chữ đến 6 pt. Nếu vẫn dài hơn max_w thì cắt và thêm dấu …"""
    s = size
    while s > 6 and pdfmetrics.stringWidth(text, font, s) > max_w:
        s -= 0.5
    if pdfmetrics.stringWidth(text, font, s) <= max_w:
        return text, s
    cut = text
    while cut and pdfmetrics.stringWidth(cut + "…", font, s) > max_w:
        cut = cut[:-1]
    return cut + "…", s


def floor_bounds(floor: dict) -> tuple[float, float, float, float]:
    xs, ys = [], []
    for room in floor.get("rooms", []):
        xs += [p[0] for p in room["polygon"]]
        ys += [p[1] for p in room["polygon"]]
    for wall in floor.get("walls", []):
        xs += [wall["p1"][0], wall["p2"][0]]
        ys += [wall["p1"][1], wall["p2"][1]]
    if not xs:
        xs, ys = [0.0, 1000.0], [0.0, 1000.0]
    margin = 800.0
    return min(xs) - margin, min(ys) - margin, max(xs) + margin, max(ys) + margin


class PlanFlowable(Flowable):
    """Một trang mặt bằng vector: chiếm toàn khung nội dung, vẽ bằng tọa độ mm đã đổi sang pt."""

    def __init__(self, model: ExportModel, floor: dict) -> None:
        super().__init__()
        self.model = model
        self.floor = floor

    def wrap(self, avail_w, avail_h):
        return avail_w, avail_h

    def draw(self) -> None:
        canv = self.canv
        floor = self.floor
        minx, miny, maxx, maxy = floor_bounds(floor)
        denom = choose_scale(maxx - minx, maxy - miny)
        k = MM / denom  # pt trên mỗi mm của bản vẽ
        ox = (FRAME_W - (maxx - minx) * k) / 2.0 - minx * k
        oy = (FRAME_H - (maxy - miny) * k) / 2.0 - miny * k - 4 * MM

        def P(p):
            return (ox + p[0] * k, oy + p[1] * k)

        canv._elv_meta = {"floor": floor["name"], "scale": denom, "kind": "plan"}
        canv.saveState()
        canv.setFont(FONT_BOLD, 11)
        canv.setFillColor(black)
        canv.drawString(0, FRAME_H - 6 * MM, f"{floor['name'].upper()}")
        self._draw_walls(canv, floor, P)
        self._draw_stairs(canv, floor, P)
        self._draw_dims(canv, floor, P)
        self._draw_rooms(canv, floor, P)
        self._draw_fov_and_coverage(canv, floor, P, k)
        self._draw_runs(canv, floor, P)
        self._draw_devices(canv, floor, P, k)
        self._draw_north(canv)
        canv.restoreState()

    def _draw_walls(self, canv, floor, P) -> None:
        gaps = openings_gaps(floor)
        walls = {w["id"]: w for w in floor.get("walls", [])}
        canv.setFillColor(COLOR_WALL)
        canv.setStrokeColor(black)
        canv.setLineWidth(0.3)
        for wall in floor.get("walls", []):
            for a, b in wall_segments(wall, gaps.get(wall["id"], [])):
                pts = [P(p) for p in wall_rect(a, b, float(wall["thickness_mm"]))]
                path = canv.beginPath()
                path.moveTo(*pts[0])
                for p in pts[1:]:
                    path.lineTo(*p)
                path.close()
                canv.drawPath(path, fill=1, stroke=1)
        for op in floor.get("openings", []) or []:
            wall = walls.get(op["wall_id"])
            if wall is None:
                continue
            p1, p2 = wall["p1"], wall["p2"]
            length = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
            if length <= 0:
                continue
            ux, uy = (p2[0] - p1[0]) / length, (p2[1] - p1[1]) / length
            nx, ny = -uy, ux
            w = float(op.get("width_mm", DOOR_FALLBACK))
            cx, cy = op["center_mm"]
            t = float(wall["thickness_mm"])
            start = (cx - ux * w / 2.0, cy - uy * w / 2.0)
            canv.setStrokeColor(black)
            if op["kind"] == "cua_di":
                hinge = P(start)
                leaf = P((start[0] + nx * w, start[1] + ny * w))
                canv.setLineWidth(0.5)
                canv.line(hinge[0], hinge[1], leaf[0], leaf[1])
                radius = math.hypot(leaf[0] - hinge[0], leaf[1] - hinge[1])
                a0 = math.degrees(math.atan2(uy, ux))
                canv.setLineWidth(0.4)
                canv.arc(hinge[0] - radius, hinge[1] - radius, hinge[0] + radius, hinge[1] + radius,
                         startAng=a0, extent=90)
            else:
                canv.setLineWidth(0.5)
                for kk in (-t / 2.0, 0.0, t / 2.0):
                    p = (start[0] + nx * kk, start[1] + ny * kk)
                    q = (p[0] + ux * w, p[1] + uy * w)
                    a, b = P(p), P(q)
                    canv.line(a[0], a[1], b[0], b[1])

    def _draw_stairs(self, canv, floor, P) -> None:
        canv.setLineWidth(0.4)
        canv.setStrokeColor(HexColor("#6D6D6D"))
        for stair in floor.get("stairs", []) or []:
            pts = [P(p) for p in stair["polygon"]]
            path = canv.beginPath()
            path.moveTo(*pts[0])
            for p in pts[1:]:
                path.lineTo(*p)
            path.close()
            canv.drawPath(path, stroke=1, fill=0)

    def _draw_dims(self, canv, floor, P) -> None:
        canv.setStrokeColor(HexColor("#7B6F00"))
        canv.setFillColor(HexColor("#7B6F00"))
        canv.setLineWidth(0.3)
        for dim in floor.get("dimensions", []) or []:
            p1, p2 = dim["p1"], dim["p2"]
            length = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
            if length <= 0:
                continue
            nx, ny = -(p2[1] - p1[1]) / length, (p2[0] - p1[0]) / length
            o = 450.0
            a = P((p1[0] + nx * o, p1[1] + ny * o))
            b = P((p2[0] + nx * o, p2[1] + ny * o))
            canv.line(a[0], a[1], b[0], b[1])
            mid = ((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0)
            canv.setFont(FONT, 6.5)
            canv.drawCentredString(mid[0], mid[1] + 2, f"{float(dim['value_mm']):.0f}")

    def _draw_rooms(self, canv, floor, P) -> None:
        canv.setFillColor(black)
        for room in floor.get("rooms", []):
            cx, cy = g.centroid(room["polygon"])
            x, y = P((cx, cy))
            name, size = _fit_text(clean(room["name"]), FONT, 8, 120)
            canv.setFont(FONT, size)
            canv.drawCentredString(x, y + 3, name)
            canv.setFont(FONT, 6.5)
            canv.drawCentredString(x, y - 6, vn(float(room.get("area_m2", 0.0)), 1) + " m²")

    def _clip_to_plan(self, canv) -> None:
        """Cắt mọi nét vẽ trong khung mặt bằng (vùng phủ và vùng nhìn có thể vượt ra ngoài trang)."""
        path = canv.beginPath()
        path.rect(0, 0, FRAME_W, FRAME_H)
        canv.clipPath(path, stroke=0, fill=0)

    def _draw_fov_and_coverage(self, canv, floor, P, k) -> None:
        walls = [{"id": w["id"], "p1": w["p1"], "p2": w["p2"]} for w in floor.get("walls", [])]
        for d in self.model.devices:
            if d["floor_id"] != floor["id"]:
                continue
            if d["type"] == "ap" and d.get("coverage"):
                x, y = P((d["x"], d["y"]))
                r = float(d["coverage"]["radius_mm"]) * k
                canv.saveState()
                self._clip_to_plan(canv)
                canv.setFillColor(COLOR_WIFI)
                canv.setFillAlpha(0.08)
                canv.setStrokeColor(COLOR_WIFI)
                canv.setDash(4, 3)
                canv.setLineWidth(0.4)
                canv.circle(x, y, r, stroke=1, fill=1)
                canv.restoreState()
            if d["type"] in ("camera_dome", "camera_body") and d.get("fov"):
                fov = d["fov"]
                pts = g.view_polygon((d["x"], d["y"]), float(fov["dir_deg"]), float(fov["angle_deg"]),
                                     float(fov["range_mm"]), walls, steps=24)
                canv.saveState()
                self._clip_to_plan(canv)
                canv.setStrokeColor(COLOR_FOV)
                canv.setDash(3, 2)
                canv.setLineWidth(0.5)
                path = canv.beginPath()
                first = P(pts[0])
                path.moveTo(*first)
                for p in pts[1:]:
                    path.lineTo(*P(p))
                path.close()
                canv.drawPath(path, stroke=1, fill=0)
                canv.restoreState()

    def _draw_runs(self, canv, floor, P) -> None:
        for run in self.model.reachable_runs:
            color = COLOR_CAM if run["device_type"] in ("camera_dome", "camera_body") else COLOR_WIFI
            canv.setStrokeColor(color)
            canv.setLineWidth(0.9)
            for seg in split_by_floor(run):
                floor_id, pts = seg[0]
                if floor_id != floor["id"]:
                    continue
                path = canv.beginPath()
                path.moveTo(*P(pts[0]))
                for p in pts[1:]:
                    path.lineTo(*P(p))
                canv.drawPath(path, stroke=1, fill=0)

    def _draw_devices(self, canv, floor, P, k) -> None:
        for d in self.model.devices:
            if d["floor_id"] != floor["id"]:
                continue
            x, y = P((d["x"], d["y"]))
            dtype = d["type"]
            code, size = _fit_text(clean(d.get("code", d["id"])), FONT, 6.5, 60)
            canv.saveState()
            if dtype == "camera_dome":
                canv.setStrokeColor(COLOR_CAM)
                canv.setFillColor(white)
                canv.setLineWidth(0.8)
                canv.circle(x, y, max(2.5, 180 * k), stroke=1, fill=1)
                canv.setFillColor(COLOR_CAM)
                canv.circle(x, y, max(1.0, 70 * k), stroke=0, fill=1)
                label_color = COLOR_CAM
            elif dtype == "camera_body":
                canv.setStrokeColor(COLOR_CAM)
                canv.setFillColor(white)
                canv.setLineWidth(0.8)
                hw, hh = max(4.0, 210 * k), max(2.2, 90 * k)
                canv.rect(x - hw, y - hh, 2 * hw, 2 * hh, stroke=1, fill=1)
                label_color = COLOR_CAM
            elif dtype == "ap":
                canv.setStrokeColor(COLOR_WIFI)
                canv.setFillColor(white)
                canv.setLineWidth(0.8)
                r = max(2.5, 150 * k)
                canv.circle(x, y, r, stroke=1, fill=1)
                canv.line(x - r * 0.6, y, x + r * 0.6, y)
                canv.line(x, y - r * 0.6, x, y + r * 0.6)
                label_color = COLOR_WIFI
            elif dtype == "rack":
                canv.setStrokeColor(COLOR_RACK)
                canv.setFillColor(HexColor("#E7D9F2"))
                canv.setLineWidth(1.0)
                hw, hh = max(4.0, 300 * k), max(3.0, 200 * k)
                canv.rect(x - hw, y - hh, 2 * hw, 2 * hh, stroke=1, fill=1)
                canv.setFont(FONT_BOLD, 7)
                canv.setFillColor(COLOR_RACK)
                label = f"{code} ({floor['name']})"
                text, sz = _fit_text(label, FONT_BOLD, 7, 150)
                canv.setFont(FONT_BOLD, sz)
                canv.drawString(x + hw + 2, y - 2, text)
                canv.restoreState()
                continue
            else:
                label_color = black
            canv.setFillColor(label_color)
            canv.setFont(FONT, size)
            canv.drawString(x + 4, y + 4, code)
            canv.restoreState()

    def _draw_north(self, canv) -> None:
        north = math.radians(float(self.model.plan["project"].get("north_deg", 0.0)))
        cx, cy = FRAME_W - 16 * MM, FRAME_H - 14 * MM
        length = 9 * MM
        tip = (cx + math.sin(north) * length, cy + math.cos(north) * length)
        canv.saveState()
        canv.setStrokeColor(black)
        canv.setLineWidth(0.8)
        canv.line(cx, cy, tip[0], tip[1])
        canv.setFont(FONT_BOLD, 9)
        canv.drawString(tip[0] + 2, tip[1] + 2, "B")
        canv.restoreState()


class NumberedCanvas(rl_canvas.Canvas):
    """Vẽ khung tên và chú giải lên mọi trang, khi đã biết tổng số trang (số tờ dạng i/N)."""

    def __init__(self, *args, **kwargs) -> None:
        self._sheet_meta = {"kind": "tables", "floor": None, "scale": None}
        self._elv_meta = dict(self._sheet_meta)
        self._elv_pages: list[dict] = []
        self._elv_info: dict = {}
        super().__init__(*args, **kwargs)

    def showPage(self) -> None:
        # Lưu trạng thái trang (kể cả thông tin tầng và tỉ lệ vẽ trên trang đó), rồi đặt lại cho trang sau.
        self._elv_pages.append({k: v for k, v in self.__dict__.items() if k != "_elv_pages"})
        self._elv_meta = dict(self._sheet_meta)
        self._startPage()

    def save(self) -> None:
        total = len(self._elv_pages)
        for index, state in enumerate(self._elv_pages, start=1):
            self.__dict__.update(state)
            self._sheet_frame(index, total, state.get("_elv_meta") or self._sheet_meta)
            super().showPage()
        super().save()

    def _sheet_frame(self, index: int, total: int, meta: dict) -> None:
        info = self._elv_info
        self.saveState()
        self.setStrokeColor(black)
        self.setLineWidth(0.6)
        # Khung tên: góc phải dưới.
        x0, y0 = PAGE_W - MARGIN_LR - 176 * MM, 8 * MM
        width, height = 176 * MM, 42 * MM
        self.rect(x0, y0, width, height, stroke=1, fill=0)
        rows = [
            ("Dự án", info["project"]),
            ("Địa chỉ", info["address"]),
            ("Người lập", info["author"]),
            ("Ngày", info["date"]),
            ("Tầng", meta.get("floor") or "Bảng số liệu tổng hợp"),
            ("Tỉ lệ", f"1:{meta['scale']}" if meta.get("scale") else "không áp dụng"),
            ("Số tờ", f"Tờ {index}/{total}"),
            ("Đơn vị", "mm (bản vẽ); m (chiều dài cáp)"),
        ]
        row_h = height / len(rows)
        for i, (label, value) in enumerate(rows):
            top = y0 + height - (i + 1) * row_h
            self.setFont(FONT_BOLD, 7.5)
            self.drawString(x0 + 3 * MM, top + row_h / 2 - 2.5, label)
            self.setFont(FONT, 7.5)
            text, size = _fit_text(str(value), FONT, 7.5, width - 30 * MM)
            self.setFont(FONT, size)
            self.drawString(x0 + 26 * MM, top + row_h / 2 - 2.5, text)
            if i < len(rows) - 1:
                self.setLineWidth(0.2)
                self.line(x0, top, x0 + width, top)
        # Chú giải: góc trái dưới.
        lx, ly = 12 * MM, 8 * MM
        self.setFont(FONT_BOLD, 8)
        self.drawString(lx, ly + 36 * MM, "Chú giải")
        legend = [
            ("camera", COLOR_CAM, "Camera dome và thân (đỏ), tuyến cáp camera (đỏ)"),
            ("ap", COLOR_WIFI, "AP wifi (xanh), vùng phủ mờ, tuyến cáp wifi (xanh)"),
            ("rack", COLOR_RACK, "Tủ rack (tím)"),
            ("fov", COLOR_FOV, "Vùng nhìn camera (nét đứt, cắt theo tường)"),
            ("wall", black, "Tường (xám), cửa đi (cung mở), cửa sổ (ba nét)"),
        ]
        for i, (kind, color, text) in enumerate(legend):
            y = ly + 30 * MM - i * 6 * MM
            self.saveState()
            self.setStrokeColor(color)
            self.setFillColor(COLOR_WALL if kind == "wall" else color)
            if kind == "fov":
                self.setDash(3, 2)
            self.rect(lx, y, 10 * MM, 2.2 * MM, stroke=1, fill=1 if kind == "wall" else 0)
            self.restoreState()
            self.setFont(FONT, 7)
            self.drawString(lx + 13 * MM, y + 0.5 * MM, text)
        self.setFont(FONT, 6.5)
        self.drawString(lx, ly + 1 * MM, SCALE_NOTE)
        self.restoreState()


def _styles() -> dict[str, ParagraphStyle]:
    return {
        "h1": ParagraphStyle("h1", fontName=FONT_BOLD, fontSize=13, leading=16, spaceAfter=6),
        "h2": ParagraphStyle("h2", fontName=FONT_BOLD, fontSize=10, leading=12, spaceBefore=5, spaceAfter=3),
        "cell": ParagraphStyle("cell", fontName=FONT, fontSize=7.2, leading=8.8),
        "cellb": ParagraphStyle("cellb", fontName=FONT_BOLD, fontSize=7.2, leading=8.8),
        "body": ParagraphStyle("body", fontName=FONT, fontSize=6.8, leading=8.2, spaceAfter=0.8),
    }


def _p(text, style) -> Paragraph:
    return Paragraph(escape(str(text)), style)


def _table(rows: list[list], widths: list[float], st: dict, header: bool = True) -> Table:
    data = []
    for r_index, row in enumerate(rows):
        style = st["cellb"] if (header and r_index == 0) else st["cell"]
        data.append([_p(c, style) for c in row])
    table = Table(data, colWidths=widths, repeatRows=1 if header else 0)
    commands = [
        ("GRID", (0, 0), (-1, -1), 0.3, HexColor("#9E9E9E")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 3),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3),
        ("TOPPADDING", (0, 0), (-1, -1), 1.2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 1.2),
    ]
    if header:
        commands.append(("BACKGROUND", (0, 0), (-1, 0), HexColor("#DCE9F2")))
    table.setStyle(TableStyle(commands))
    return table


def bins_summary(model: ExportModel) -> str:
    """Một dòng tóm tắt các thùng 305 m (chi tiết từng tuyến trong sheet Xếp thùng của Excel)."""
    parts = [f"{b['id']}: {len(b['cut_runs'])} tuyến, đã dùng {vn(b['used_mm'] / 1000.0, 1)} m, "
             f"còn dư {vn(b['remaining_m'], 1)} m" for b in model.result["bins"]]
    return f"{len(parts)} thùng. " + "; ".join(parts) if parts else "Không có thùng (chưa có tuyến)."


def tables_story(model: ExportModel) -> list:
    st = _styles()
    width = FRAME_W
    summ = model.result["summary"]
    bom = model.result["bom"]
    story: list = [Paragraph(escape("Bảng số liệu tổng hợp"), st["h1"])]

    story.append(Paragraph(escape("1. Số liệu chính"), st["h2"]))
    sto = bom["storage"]
    nvr = bom["nvr"]
    sw = bom["switch"]
    rack = bom["rack"]
    verdict = "Đạt giới hạn" if summ["longest_m"] <= summ["limit_m"] else "VƯỢT giới hạn"
    main_rows = [
        ["Hạng mục", "Giá trị"],
        ["Camera dome / camera thân / AP wifi",
         f"{len(model.devices_of('camera_dome'))} / {len(model.devices_of('camera_body'))} / {len(model.aps)} cái"],
        ["Đầu ghi NVR", f"{nvr['units']} đầu x {nvr['channels_per_unit']} kênh (cần {nvr['needed']} kênh, có dự phòng 20%)"],
        [f"Dung lượng ghi hình {sto['days']} ngày",
         f"{vn(sto['tb'], 2)} TB thập phân (= {vn(sto['tib'], 2)} TiB), camera x {vn(sto['bitrate_mbps'], 0)} Mbps"],
        ["Ổ cứng", f"{sto['disk_count']} ổ x {vn(sto['disk_tb'], 0)} TB"],
        ["Switch PoE", f"{sw['count']} cái x {sw['ports_each']} cổng; PoE có dự phòng {vn(bom['poe']['watts_with_spare'], 0)} W"],
        ["Tủ rack", f"{rack['cabinet_u'] or '?'}U (cần {rack['used_u']}U)"],
        ["Số tuyến cáp", f"{summ['runs']} tuyến; tổng chiều dài {vn(summ['total_cable_m'], 1)} m"],
        ["Tuyến dài nhất / giới hạn TIA", f"{vn(summ['longest_m'], 1)} m / {summ['limit_m']:g} m: {verdict}"],
        ["Thùng cáp Cat6 305 m", bins_summary(model)],
    ]
    # Hai cặp (nhãn, giá trị) trên mỗi dòng để bảng ngắn hơn (nhà một tầng phải vừa 2 trang).
    pairs = main_rows[1:]
    half = (len(pairs) + 1) // 2
    paired = [["Hạng mục", "Giá trị", "Hạng mục", "Giá trị"]]
    for i in range(half):
        left = pairs[i]
        right = pairs[i + half] if i + half < len(pairs) else ["", ""]
        paired.append(left + right)
    story.append(_table(paired, [width * 0.15, width * 0.35, width * 0.15, width * 0.35], st))

    story.append(Paragraph(escape("2. Vật tư"), st["h2"]))
    mat_rows = [["Mã", "Hạng mục", "Số lượng", "Đơn vị", "Công thức", "Giả định"]]
    for item in bom["items"]:
        mat_rows.append([item["code"], item["name"], vn(float(item["qty"]), 0) if float(item["qty"]).is_integer()
                         else vn(float(item["qty"]), 2), item["unit"], item["formula"],
                         "Có (rules.json)" if item["assumed"] else "Không"])
    story.append(_table(mat_rows, [width * 0.07, width * 0.2, width * 0.08, width * 0.07, width * 0.46, width * 0.12], st))

    story.append(Paragraph(escape("3. Tuyến cáp (hình sao về rack)"), st["h2"]))
    run_rows = [["Mã tuyến", "Thiết bị", "Tầng", "Đi ngang (m)", "Lên/xuống (m)", "Dự phòng (m)", "Tổng (m)",
                 "Thùng", "TIA"]]
    for run in model.runs:
        run_rows.append([
            run["id"], run.get("device_code", ""), model.floor_name(run.get("floor_id", "")),
            vn(run["horizontal_mm"] / 1000.0, 2), vn(run["vertical_mm"] / 1000.0, 2),
            vn(run["slack_mm"] / 1000.0, 2), vn(run["total_m"], 1), run.get("bin_id") or "—",
            TIA_LABEL.get(run.get("tia_status", ""), "Xem cảnh báo"),
        ])
    cw = [0.14, 0.1, 0.1, 0.09, 0.1, 0.1, 0.08, 0.07, 0.22]
    story.append(_table(run_rows, [width * c for c in cw], st))

    story.append(Paragraph(escape("4. Cảnh báo"), st["h2"]))
    warn_rows = [["Mức", "Nội dung"]]
    for w in model.result["warnings"]:
        level = "Lỗi" if w.get("severity") == "error" else "Cảnh báo"
        warn_rows.append([level, w["message"]])
    if len(warn_rows) == 1:
        warn_rows.append(["Không", "Không có cảnh báo."])
    story.append(_table(warn_rows, [width * 0.1, width * 0.9], st))

    story.append(Paragraph(escape("5. Ghi chú và giả định"), st["h2"]))
    notes = [
        "Đơn vị bản vẽ là mm. Chiều dài cáp là m, làm tròn lên 0,1 m mỗi tuyến, sau hao hụt 10% áp lên tổng.",
        SCALE_NOTE,
        "Tiêu chuẩn: TIA-568 (90 m). TCVN 9207:2012 áp dụng cho nhà ở và công trình công cộng. "
        "TCVN 9208:2012 áp dụng cho công trình công nghiệp. Chưa xác minh điều khoản TCVN nào.",
        "Các giá trị có 'Có (rules.json)' trong mục 2 là giả định, chưa đối chiếu catalogue thiết bị thật.",
    ]
    if model.plan.get("project", {}).get("source", {}).get("kind") == "mau_tu_tao":
        notes.append("Mặt bằng do hệ thống tạo mẫu (mô phỏng), không phải bản vẽ thật của công trình.")
    notes += list(model.result["assumptions"])
    # Ghi chú chia hai cột để tiết kiệm chiều cao trang (nhà một tầng phải vừa 2 trang).
    half = (len(notes) + 1) // 2
    left = [_p(t, st["body"]) for t in notes[:half]]
    right = [_p(t, st["body"]) for t in notes[half:]]
    notes_table = Table([[left, right]], colWidths=[width / 2.0, width / 2.0])
    notes_table.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                                     ("RIGHTPADDING", (0, 0), (-1, -1), 8)]))
    story.append(notes_table)
    return story


def build_pdf(model: ExportModel) -> bytes:
    """Sinh PDF (bytes). Không ghi file ở đây."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=landscape(A3), leftMargin=MARGIN_LR, rightMargin=MARGIN_LR,
        topMargin=MARGIN_TOP, bottomMargin=MARGIN_BOTTOM,
        title=f"Bản vẽ ELV - {clean(model.project_name)}", author=clean(model.author),
        subject="Mặt bằng thiết bị ELV, cáp và vật tư",
    )
    story: list = []
    for floor in model.floors:
        story.append(PlanFlowable(model, floor))
        story.append(PageBreak())
    story += tables_story(model)

    info = {
        "project": clean(model.project_name),
        "address": clean(model.address or "(chưa có)"),
        "author": clean(model.author),
        "date": f"{model.issued_on:%d/%m/%Y}",
    }

    def canvas_factory(*args, **kwargs):
        canv = NumberedCanvas(*args, **kwargs)
        canv._elv_info = info
        return canv

    doc.build(story, canvasmaker=canvas_factory)
    return buf.getvalue()
