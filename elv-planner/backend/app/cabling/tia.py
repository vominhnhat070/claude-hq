"""Kiểm tra TIA-568 cho từng tuyến và lấp đầy ống luồn, máng cáp theo đoạn trục chính.

Tham chiếu: TIA-568 (kênh ngang tối đa 90 m, permanent link ước tính = tổng tuyến), TIA-569 (ống, máng).
Lưu ý: TCVN 9208:2012 áp dụng cho công trình công nghiệp. Nhà ở và công cộng dùng TCVN 9207:2012.
Chưa xác minh điều khoản TCVN nào. Mọi con số lấy từ rules.json, đánh dấu assumed khi là giả định.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence

from app.design import geometry as g
from app.validation import RULES

_TIA = RULES["tia"]
MAX_CHANNEL_M = float(_TIA["max_channel_m"]["value"])
WARNING_M = float(_TIA["warning_length_m"]["value"])
POWER_SEPARATION_MM = float(_TIA["power_separation_mm"]["value"])
CONDUIT_MAX_FILL = float(_TIA["conduit_fill_pct"]["value"])
TRAY_MAX_FILL = float(_TIA["tray_fill_pct"]["value"])
CONDUIT_SIZES_MM: dict[str, float] = {k: float(v) for k, v in _TIA["conduit_sizes_mm"]["value"].items()}
TRAY_SIZES_MM: list[tuple[float, float]] = [(float(w), float(h)) for w, h in _TIA["tray_sizes_mm"]["value"]]
CAT6_MM = float(RULES["cable"]["cat6_outer_diameter_mm"]["value"])
PATCH_EACH_END_M = float(_TIA["patch_cord_each_end_m"]["value"])


def conduit_fill(cables: int, cable_mm: float, inner_mm: float) -> float:
    """Tỷ lệ lấp đầy của ống tròn (theo tỷ lệ diện tích, hệ số π triệt tiêu)."""
    return cables * (cable_mm / inner_mm) ** 2


def tray_fill(cables: int, cable_mm: float, width_mm: float, height_mm: float) -> float:
    """Tỷ lệ lấp đầy của máng chữ nhật (diện tích cáp / diện tích lòng máng)."""
    return cables * math.pi * (cable_mm / 2.0) ** 2 / (width_mm * height_mm)


def choose_conduit(cables: int, cable_mm: float, sizes: Mapping[str, float], max_fill_pct: float) -> str | None:
    """Cỡ ống nhỏ nhất (theo lòng trong) có lấp đầy không vượt ngưỡng. None nếu không cỡ nào đạt."""
    for name, inner in sorted(sizes.items(), key=lambda kv: kv[1]):
        if conduit_fill(cables, cable_mm, inner) * 100.0 <= max_fill_pct + 1e-9:
            return name
    return None


def choose_tray(cables: int, cable_mm: float, sizes: Sequence[tuple[float, float]], max_fill_pct: float):
    """Máng nhỏ nhất (theo diện tích) có lấp đầy không vượt ngưỡng. None nếu không cỡ nào đạt."""
    for w, h in sorted(sizes, key=lambda wh: wh[0] * wh[1]):
        if tray_fill(cables, cable_mm, w, h) * 100.0 <= max_fill_pct + 1e-9:
            return (w, h)
    return None


def run_tia_status(total_m: float | None, path_found: bool = True) -> dict:
    """Trạng thái TIA của một tuyến theo TỔNG (đã có hao hụt): trên 90 m là đỏ, từ 80 m là vàng."""
    if not path_found or total_m is None:
        return {"status": "error", "code": "khong_co_duong",
                "message": "Không tìm được đường đi cáp trên mặt bằng. Kiểm tra thiết bị có nằm trong phòng "
                           "và có lối thông tới rack."}
    if total_m > MAX_CHANNEL_M + 1e-9:
        return {"status": "error", "code": "vuot_90m",
                "message": f"Tuyến dài {total_m:.1f} m, vượt {MAX_CHANNEL_M:g} m (TIA-568). "
                           "Đổi vị trí rack hoặc thiết bị, hoặc thêm điểm trung gian."}
    if total_m >= WARNING_M - 1e-9:
        return {"status": "warning", "code": "gan_nguong",
                "message": f"Tuyến {total_m:.1f} m, sát ngưỡng {MAX_CHANNEL_M:g} m "
                           f"(cảnh báo từ {WARNING_M:g} m)."}
    return {"status": "ok", "code": "dat", "message": f"Tuyến {total_m:.1f} m, đạt TIA-568."}


def infrastructure(edges: Mapping[str, tuple[float, int]], cable_mm: float,
                   conduit_sizes: Mapping[str, float], conduit_max_fill_pct: float,
                   tray_sizes: Sequence[tuple[float, float]], tray_max_fill_pct: float) -> dict:
    """Chọn ống hoặc máng cho từng đoạn trục chính. edges: mã đoạn -> (chiều dài mm, số cáp chung)."""
    segments = []
    errors = []
    conduit_m = 0.0
    tray_m = 0.0
    for edge_id in sorted(edges):
        length_mm, cables = edges[edge_id]
        if cables <= 0:
            continue
        length_m = round(length_mm / 1000.0, 6)
        name = choose_conduit(cables, cable_mm, conduit_sizes, conduit_max_fill_pct)
        if name is not None:
            fill = conduit_fill(cables, cable_mm, conduit_sizes[name]) * 100.0
            segments.append({"edge": edge_id, "length_m": length_m, "cables": cables, "kind": "ong",
                             "size": name, "fill_pct": round(fill, 1)})
            conduit_m += length_m
            continue
        tray = choose_tray(cables, cable_mm, tray_sizes, tray_max_fill_pct)
        if tray is not None:
            fill = tray_fill(cables, cable_mm, *tray) * 100.0
            segments.append({"edge": edge_id, "length_m": length_m, "cables": cables, "kind": "mang",
                             "size": tray, "fill_pct": round(fill, 1)})
            tray_m += length_m
            continue
        errors.append({"code": "thieu_ong_mang",
                       "message": f"Đoạn trục {edge_id} có {cables} cáp, không có ống hay máng nào đạt lấp đầy. "
                                  "Tách tuyến hoặc đổi máng lớn hơn.",
                       "ref": edge_id})
    return {"segments": segments, "errors": errors,
            "conduit_m": round(conduit_m, 6), "tray_m": round(tray_m, 6)}


def _seg_distance(a, b, c, d) -> float:
    """Khoảng cách nhỏ nhất giữa hai đoạn (0 nếu cắt nhau)."""
    if g.segments_intersect(a, b, c, d):
        return 0.0
    return min(g.dist_point_segment(a, c, d), g.dist_point_segment(b, c, d),
               g.dist_point_segment(c, a, b), g.dist_point_segment(d, a, b))


def power_clearance(runs: Mapping[str, Sequence[tuple]], power_segments: Sequence[tuple] | None,
                    min_mm: float = POWER_SEPARATION_MM) -> dict:
    """Kiểm tra cáp mạng cách cáp điện tối thiểu min_mm. Không có dữ liệu cáp điện thì ghi chưa kiểm tra được."""
    if power_segments is None:
        return {"status": "chua_kiem_tra", "message": "chưa kiểm tra được, cần hiện trường", "violations": []}
    violations = []
    for run_id in sorted(runs):
        gap = math.inf
        for fa, p, q in runs[run_id]:
            for fb, r, s in power_segments:
                if fa == fb:
                    gap = min(gap, _seg_distance(p, q, r, s))
        if gap < min_mm - 1e-9:
            violations.append({"run_id": run_id, "min_gap_mm": round(gap, 1)})
    status = "canh_bao" if violations else "ok"
    message = (f"{len(violations)} tuyến chạy sát cáp điện (dưới {min_mm:g} mm)."
               if violations else f"Mọi tuyến cách cáp điện từ {min_mm:g} mm.")
    return {"status": status, "message": message, "violations": violations}
