"""Quy đổi đơn vị và tỉ lệ: INSUNITS -> mm, đoán đơn vị, loại ngoại lai, tỉ lệ pixel -> mm.

Hàm thuần (không I/O) để kiểm thử dễ. Mọi kết quả đoán đều được gắn cờ giả định.
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass

# Mã $INSUNITS của DXF -> hệ số mm trên một đơn vị bản vẽ. Mã 0 (không xác định) không có hệ số.
_INSUNITS_MM = {1: 25.4, 2: 304.8, 4: 1.0, 5: 10.0, 6: 1000.0}

# Kích thước toàn nhà hợp lý (mm) dùng để đoán đơn vị: từ 2 m đến 80 m.
PLAUSIBLE_EXTENT_MM = (2000.0, 80000.0)
# Thứ tự ưu tiên khi đoán: mm, cm, m.
_GUESS_FACTORS = ((1.0, "mm"), (10.0, "cm"), (1000.0, "m"))

# Tỉ lệ giả định khi không có số đo nào trong ảnh: 25 mm mỗi pixel.
DEFAULT_MM_PER_PX = 25.0
# Hệ số MAD chuẩn hóa để so sánh với độ lệch chuẩn, và ngưỡng loại ngoại lai (modified z-score).
_MAD_SCALE = 1.4826
_OUTLIER_Z = 3.5


def insunits_factor(code: int | None) -> float | None:
    """Hệ số mm cho mã INSUNITS. Trả None nếu mã không xác định (0) hoặc không hỗ trợ."""
    if code is None:
        return None
    return _INSUNITS_MM.get(int(code))


def guess_factor_from_extent(extent_units: float) -> tuple[float, str]:
    """Đoán hệ số mm khi INSUNITS = 0, dựa trên kích thước toàn bản vẽ.

    Trả (hệ số, phương pháp). Phương pháp "theo_kich_thuoc" nếu có một đơn vị cho kích thước hợp lý,
    "mac_dinh_mm" nếu không đơn vị nào hợp lý (khi đó người dùng phải xác nhận).
    """
    low, high = PLAUSIBLE_EXTENT_MM
    if extent_units and extent_units > 0:
        for factor, _name in _GUESS_FACTORS:
            if low <= extent_units * factor <= high:
                return factor, "theo_kich_thuoc"
    return 1.0, "mac_dinh_mm"


# Kiểm tra chéo INSUNITS với dữ liệu thật (giả định, ghi trong ASSUMPTIONS.md mục 8).
# Số đo kích thước (trung vị) của mặt bằng nhà ở và công trình nhỏ nằm trong khoảng 0,3 m đến 30 m.
PLAUSIBLE_DIM_MEDIAN_MM = (300.0, 30000.0)
# Phạm vi toàn bản vẽ (gồm cả khung tên có thể lớn hơn nhà) nằm trong 2 m đến 200 m.
PLAUSIBLE_DRAWING_EXTENT_MM = (2000.0, 200000.0)
# Cần ít nhất ngần này số đo thì mới tin trung vị của chúng.
_MIN_DIMS_FOR_MEDIAN = 2
# Thứ tự thử khi sửa đơn vị: mm, cm, m (phổ biến nhất trước), rồi inch, foot.
_CANDIDATE_FACTORS = ((1.0, "milimét"), (10.0, "xentimét"), (1000.0, "mét"), (25.4, "inch"), (304.8, "foot"))
FACTOR_NAMES = {1.0: "milimét", 10.0: "xentimét", 1000.0: "mét", 25.4: "inch", 304.8: "foot"}


@dataclass(frozen=True)
class UnitsResolution:
    """Kết quả chốt đơn vị bản vẽ.

    status: "khai_bao" (tin INSUNITS), "sua_lai" (INSUNITS mâu thuẫn dữ liệu, đã đổi), "nghi_ngo"
    (mâu thuẫn nhưng không có đơn vị nào hợp lý, giữ khai báo), "doan" (INSUNITS = 0, đoán theo dữ liệu).
    """

    factor: float
    assumed: bool
    status: str
    declared_factor: float | None


def _plausible(factor: float, extent_units: float, dim_values: list[float]) -> bool | None:
    """Đơn vị này có làm dữ liệu nằm trong khoảng hợp lý không. None nếu không có bằng chứng nào."""
    checks: list[bool] = []
    dims = [v for v in dim_values if v and v > 0]
    if len(dims) >= _MIN_DIMS_FOR_MEDIAN:
        low, high = PLAUSIBLE_DIM_MEDIAN_MM
        checks.append(low <= statistics.median(dims) * factor <= high)
    if extent_units and extent_units > 0:
        low, high = PLAUSIBLE_DRAWING_EXTENT_MM
        checks.append(low <= extent_units * factor <= high)
    if not checks:
        # Một số đo lẻ chưa đủ tin để kết luận đúng, nhưng đủ để loại một giá trị vô lý.
        if len(dims) == 1:
            low, high = PLAUSIBLE_DIM_MEDIAN_MM
            return low <= dims[0] * factor <= high
        return None
    return all(checks)


def resolve_units(declared_code: int | None, extent_units: float, dim_values: list[float]) -> UnitsResolution:
    """Chốt hệ số mm cho bản vẽ DXF, kiểm tra chéo INSUNITS với số đo kích thước và phạm vi bản vẽ.

    - INSUNITS hợp lý với dữ liệu (hoặc không có bằng chứng): tin khai báo.
    - INSUNITS mâu thuẫn dữ liệu: thử mm, cm, m, inch, foot, lấy đơn vị đầu tiên làm dữ liệu hợp lý, đánh dấu giả định.
      Không đơn vị nào hợp lý thì giữ khai báo và báo nghi ngờ.
    - INSUNITS = 0 hoặc không hỗ trợ: đoán theo số đo rồi theo phạm vi (như trước đây).
    """
    declared = insunits_factor(declared_code)
    if declared is not None:
        verdict = _plausible(declared, extent_units, dim_values)
        if verdict is not False:
            return UnitsResolution(declared, False, "khai_bao", declared)
        for factor, _name in _CANDIDATE_FACTORS:
            if factor != declared and _plausible(factor, extent_units, dim_values):
                return UnitsResolution(factor, True, "sua_lai", declared)
        return UnitsResolution(declared, False, "nghi_ngo", declared)

    for factor, _name in _GUESS_FACTORS:
        if _plausible(factor, extent_units, dim_values):
            has_evidence = len([v for v in dim_values if v and v > 0]) >= 1 or extent_units > 0
            if has_evidence:
                return UnitsResolution(factor, True, "doan", None)
    factor, _method = guess_factor_from_extent(extent_units)
    return UnitsResolution(factor, True, "doan", None)


def reject_outliers(values: list[float]) -> tuple[list[float], int]:
    """Loại giá trị ngoại lai bằng MAD (modified z-score). Trả (giá trị giữ lại, số bị loại).

    Dưới 3 giá trị thì không loại (không đủ dữ liệu để phân biệt). Nếu MAD bằng 0, giữ các giá trị
    bằng trung vị và loại phần còn lại.
    """
    if len(values) < 3:
        return list(values), 0
    median = statistics.median(values)
    mad = statistics.median(abs(v - median) for v in values)
    if mad == 0:
        kept = [v for v in values if v == median]
        return kept, len(values) - len(kept)
    limit = _OUTLIER_Z * _MAD_SCALE * mad
    kept = [v for v in values if abs(v - median) <= limit]
    return kept, len(values) - len(kept)


@dataclass(frozen=True)
class ScaleResult:
    mm_per_px: float
    samples: int
    rejected: int
    spread: float  # độ phân tán tương đối (MAD chuẩn hóa / trung vị), 0 là hoàn toàn đồng nhất
    assumed: bool
    needs_confirmation: bool


def scale_from_pairs(pairs: list[tuple[float, float]]) -> ScaleResult | None:
    """Tỉ lệ mm/px từ các cặp (số đo mm, khoảng cách px). Trả None nếu không có cặp hợp lệ.

    Cặp có khoảng cách px không dương bị bỏ qua. Mỗi cặp cho một tỉ lệ = mm / px, sau đó loại ngoại lai
    và lấy trung vị. Chỉ một mẫu hợp lệ thì vẫn trả kết quả nhưng cần xác nhận.
    """
    ratios = [mm / px for mm, px in pairs if mm > 0 and px > 0]
    if not ratios:
        return None
    kept, rejected = reject_outliers(ratios)
    median = statistics.median(kept)
    if len(kept) >= 2:
        mad = statistics.median(abs(r - median) for r in kept)
        spread = (_MAD_SCALE * mad) / median
    else:
        spread = 0.0
    return ScaleResult(
        mm_per_px=median,
        samples=len(kept),
        rejected=rejected,
        spread=round(spread, 4),
        assumed=False,
        needs_confirmation=len(kept) < 2 or spread > 0.05,
    )
