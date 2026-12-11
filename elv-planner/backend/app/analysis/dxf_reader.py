"""Đọc bản vẽ DXF bằng ezdxf và dựng mặt bằng (plan) theo plan.schema.json.

Quy trình:
1. Kiểm tra chữ ký DXF (SECTION + HEADER/$ACADVER) rồi đọc file. Chỉ thử chế độ phục hồi khi có chữ ký.
   Đếm thực thể bằng iterator, dừng ngay khi vượt giới hạn.
2. Quy đổi đơn vị theo $INSUNITS. Nếu bằng 0 thì đoán theo kích thước và đánh dấu giả định.
3. Thu thập tường (polyline khép kín hình chữ nhật, hoặc cặp nét song song tạo độ dày, hoặc nét đơn
   với độ dày mặc định giả định), cửa (cung ARC, nét cửa, block tên cửa, bộ 3 nét cửa sổ), nhãn phòng
   (TEXT/MTEXT có từ khóa phòng), sân (polyline khép kín ngoài tường), kích thước (DIMENSION), cầu thang.
   Có ngân sách: tổng nét/đỉnh/thực thể, số thao tác lưới, và thời gian. Vượt thì dừng sớm với thông báo.
4. Tách tầng theo khoảng cách bản vẽ. Mỗi tầng: lưới ô 50 mm, cửa được coi là vách kín, loang từ
   điểm đặt nhãn để ra vùng phòng; nếu loang thoát ra ngoài thì dùng hình chữ nhật quanh nhãn (cần xác nhận).
5. DIỆN TÍCH LÀ THÔNG THỦY: phòng chỉ gồm ô lòng phòng (không lấn vào tường). Sau khi loang, các cạnh
   vuông góc được đưa về MÉP TRONG của tường đỡ (tâm tường ± nửa độ dày), nên diện tích khớp lòng thông thủy.

Lỗi đọc trả DxfError với thông báo tiếng Việt. Không đưa nội dung bản vẽ vào log.
"""

from __future__ import annotations

import logging
import math
import re
import time
import uuid
from array import array
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path

import ezdxf
from ezdxf import recover

from app.analysis.limits import (
    MAX_DIMENSIONS,
    MAX_OPENINGS,
    MAX_ROOMS,
    MAX_STAIRS,
    MAX_WALLS,
    cap_warnings,
)
from app.analysis.room_types import OUTDOOR_TYPES, classify_room_name, clean_label, fold, is_room_label
from app.analysis import elv_layout
from app.analysis.aec_walls import clean_boxes
from app.analysis.units import FACTOR_NAMES, UnitsResolution, resolve_units
from app.analysis.wall_merge import merge_collinear

MAX_ENTITIES_DEFAULT = 200_000
CELL_MM = 50.0
MIN_RASTER_WALL_CELLS = 1.5  # tường mỏng hơn mức này (số ô lưới) được nâng lên khi dựng lưới để không rò
MAX_CELLS = 4_000_000
MAX_ROOM_AREA_MM2 = 400e6  # 400 m²: vượt mức này coi như loang bị thoát ra ngoài
DEFAULT_WALL_MM = 100.0
PAIR_MIN_MM, PAIR_MAX_MM = 50.0, 600.0
MAX_PAIR_SCAN = 400  # số nét so sánh tối đa khi ghép cặp tường (chặn độ phức tạp bậc hai)
JOIN_GAP_MM = 3000.0
DOOR_WIDTH_DEFAULT_MM = 900.0
MIN_OPENING_MM = 300.0  # định dạng mặt bằng (plan.schema.json) yêu cầu width_mm của cửa từ 300 mm
# Vách kính thường vẽ bằng polyline chữ nhật rất mỏng (10 mm) trên lớp cửa; cánh cửa cũng là polyline mỏng nhưng
# một đầu nằm đúng tâm bản lề của cung cửa. Mỏng và dài mà không có bản lề thì là vách kính (giả định).
GLASS_MAX_THICKNESS_MM = 20.0
GLASS_MIN_LEN_MM = 1000.0
# Cửa sổ vẽ bằng block con của block cửa: hình mỏng (dày <= 300 mm), dài 600-3500 mm, tỉ lệ từ 4 trở lên (giả định).
WINDOW_BLOCK_MAX_THICK_MM = 300.0
WINDOW_BLOCK_LEN_MM = (600.0, 3500.0)
WINDOW_BLOCK_MIN_ASPECT = 4.0
# Cửa, cung cửa, cửa sổ nằm xa mọi tầng quá mức này là của bản vẽ chi tiết đặt ngoài mặt bằng, không thuộc tầng nào.
ASSUMED_STOREY_HEIGHT_MM = 3600.0  # chiều cao tầng giả định khi bản vẽ không ghi cao độ tầng trên
DOOR_FLOOR_REACH_MM = 3000.0
DIM_FLOOR_REACH_MM = 6000.0  # kích thước xa tầng hơn mức này (bản vẽ chi tiết) bị bỏ
WINDOW_SPREAD_MAX_MM = 600.0
ENDPOINT_TOL_MM = 80.0
MARGIN_MM = 1000.0
REACH_MM = 2200.0  # khoảng với tới của tường khi tìm tường gần cửa (lớn hơn tol + 1500 mm)

# Ngân sách công việc: giới hạn cứng để một file không làm treo hay ngốn bộ nhớ tiến trình.
MAX_PRIMITIVES = 200_000  # số thực thể được xử lý (nét, cung, nhãn, kích thước, khối)
MAX_VERTICES = 1_000_000  # tổng số đỉnh polyline
MAX_GRID_WORK = 60_000_000  # số thao tác trên lưới ô cho cả bản vẽ
WORK_SECONDS = 40.0  # thời gian xử lý tối đa cho một bản vẽ (giây)
DXF_HEAD_BYTES = 65536
_SECTION_RE = re.compile(rb"(?m)^\s*0\s*\r?\n\s*SECTION\s*\r?$")

TOO_COMPLEX = (
    "Bản vẽ quá phức tạp (quá nhiều nét, cung, nhãn hoặc ô lưới). "
    "Hãy xóa bớt nét thừa hoặc xuất lại chỉ các lớp tường, cửa, nhãn."
)
TOO_SLOW = (
    "Bản vẽ quá phức tạp: xử lý quá lâu. "
    "Hãy xóa bớt nét thừa hoặc xuất lại chỉ các lớp tường, cửa, nhãn."
)

_TITLE_RE = re.compile(r"tang\s*(\d+)")
_ELEV_RE = re.compile(r"cao do\s*(-?\d+(?:\.\d+)?)")
# Ký hiệu cao độ dạng "+0.250" (mét, 3 số lẻ), thường là thuộc tính của block cao độ.
_LEVEL_RE = re.compile(r"^\s*([+-]\d+[.,]\d{3})\s*$")

WALL_KEYS = ("tuong", "wall")
DOOR_KEYS = ("cua", "door", "window")
SITE_KEYS = ("san", "site", "outdoor", "ngoai")
STAIR_KEYS = ("cau thang", "stair")
# Cột: không phải tường, nhưng chặn đường loang phòng.
COLUMN_KEYS = ("cols", "column", " cot")
# Lưới trục: nét thẳng ngang/đứng dài trên layer trục. Dùng dựng phòng khi tường không khép kín.
AXIS_KEYS = ("grid", "truc", "axis")
AXIS_MIN_LEN_MM = 3000.0
AXIS_MERGE_MM = 50.0  # hai trục cách nhau dưới mức này coi là một
# Cụm tường cách khung tên tầng gần nhất quá mức này (phương ngang) là nét lạc ngoài hình.
TITLE_REACH_MM = 20000.0
EXCLUDE_KEYS = DOOR_KEYS + SITE_KEYS + STAIR_KEYS + COLUMN_KEYS + (
    "kich", "dim", "truc", "shaft", "thiet bi", "device", "chu", "text", "title", "khung",
    "furn", "sanr", "lans", "symb", "ceiling", "levl", "tree", "hight", "note", "tiling", "equip", "fixt",
    "mask", "elev", "rev", "grid", "defpoints", "flor")

# Tường nhận theo hình dạng (bản vẽ thật hay để tường ở layer nội thất hoặc layer tự đặt):
# hình chữ nhật kín, dày SHAPE_WALL_MIN..MAX mm, dài từ SHAPE_WALL_MIN_LEN mm, trên layer không phải chú thích.
SHAPE_WALL_MIN_MM = 8.0
SHAPE_WALL_MAX_MM = 400.0
SHAPE_WALL_MIN_LEN_MM = 1000.0
SHAPE_SKIP_KEYS = DOOR_KEYS + SITE_KEYS + STAIR_KEYS + COLUMN_KEYS + (
    "kich", "dim", "truc", "chu", "text", "title", "khung", "grid", "anno", "defpoints", "ceiling",
    "levl", "note", "symb", "tiling", "mask", "elev", "rev", "hatch", "patt")


class DxfError(ValueError):
    """Lỗi đọc DXF. Thông báo tiếng Việt, dùng được trực tiếp cho người dùng."""


class _Budget:
    """Ngân sách công việc của một lần đọc. Vượt ngưỡng thì ném DxfError ngay (dừng sớm)."""

    def __init__(self) -> None:
        self.started = time.monotonic()
        self.primitives = 0
        self.vertices = 0
        self.grid_work = 0

    def take(self, primitives: int = 0, vertices: int = 0) -> None:
        self.primitives += primitives
        self.vertices += vertices
        if self.primitives > MAX_PRIMITIVES or self.vertices > MAX_VERTICES:
            raise DxfError(TOO_COMPLEX)

    def grid(self, work: int) -> None:
        self.grid_work += work
        if self.grid_work > MAX_GRID_WORK:
            raise DxfError(TOO_COMPLEX)

    def check_time(self) -> None:
        if time.monotonic() - self.started > WORK_SECONDS:
            raise DxfError(TOO_SLOW)


@dataclass
class _Wall:
    """Tường: hoặc đa giác (poly) đã biết khung, hoặc đoạn tâm (p1-p2) với độ dày."""

    p1: tuple[float, float] | None
    p2: tuple[float, float] | None
    thickness: float
    poly: list[tuple[float, float]] | None = None
    assumed_thickness: bool = False
    material: str = "gach"  # "vach_nhe" cho vách kính (định dạng mặt bằng không có loại kính riêng)

    def bbox(self) -> tuple[float, float, float, float]:
        if self.poly:
            xs = [p[0] for p in self.poly]
            ys = [p[1] for p in self.poly]
            return min(xs), min(ys), max(xs), max(ys)
        assert self.p1 and self.p2
        return (min(self.p1[0], self.p2[0]), min(self.p1[1], self.p2[1]),
                max(self.p1[0], self.p2[0]), max(self.p1[1], self.p2[1]))


@dataclass
class _Items:
    walls: list[_Wall] = field(default_factory=list)
    line_walls: list[tuple[tuple[float, float], tuple[float, float]]] = field(default_factory=list)
    door_lines: list[tuple[tuple[float, float], tuple[float, float]]] = field(default_factory=list)
    door_arcs: list[tuple[tuple[float, float], float, float, float]] = field(default_factory=list)
    door_blocks: list[tuple[str, tuple[float, float]]] = field(default_factory=list)
    texts: list[tuple[str, float, float, float]] = field(default_factory=list)
    columns: list[list[tuple[float, float]]] = field(default_factory=list)
    axis_lines: list[tuple[tuple[float, float], tuple[float, float]]] = field(default_factory=list)
    site_polys: list[list[tuple[float, float]]] = field(default_factory=list)
    stair_polys: list[list[tuple[float, float]]] = field(default_factory=list)
    dims: list[tuple[float, tuple[float, float], tuple[float, float]]] = field(default_factory=list)
    glass_walls: list[_Wall] = field(default_factory=list)  # vách kính vẽ bằng polyline mỏng trên lớp cửa
    windows: list[tuple[tuple[float, float], float]] = field(default_factory=list)  # (tâm, bề rộng) cửa sổ


class _Buckets:
    """Lưới băm: gắn mục (số thứ tự) vào các ô. Truy vấn lân cận mà không quét toàn bộ danh sách."""

    def __init__(self, cell: float) -> None:
        self.cell = cell
        self.map: dict[tuple[int, int], list[int]] = {}

    def _key(self, x: float, y: float) -> tuple[int, int]:
        return math.floor(x / self.cell), math.floor(y / self.cell)

    def add_box(self, box: tuple[float, float, float, float], item: int) -> None:
        i0, j0 = self._key(box[0], box[1])
        i1, j1 = self._key(box[2], box[3])
        for i in range(i0, i1 + 1):
            for j in range(j0, j1 + 1):
                self.map.setdefault((i, j), []).append(item)

    def near(self, x: float, y: float, radius: float) -> list[int]:
        i0, j0 = self._key(x - radius, y - radius)
        i1, j1 = self._key(x + radius, y + radius)
        found: set[int] = set()
        for i in range(i0, i1 + 1):
            for j in range(j0, j1 + 1):
                found.update(self.map.get((i, j), ()))
        return sorted(found)


def analyze_dxf(path: Path, *, max_entities: int = MAX_ENTITIES_DEFAULT,
                wall_boxes: list | None = None) -> dict:
    """Đọc DXF và trả {plan, warnings, scale}. Ném DxfError nếu file hỏng, quá lớn hoặc quá phức tạp.

    wall_boxes: khung bao (x0, y0, x1, y1, mm) của tường AEC đọc từ AutoCAD (DXF không ghi loại tường này).
    Khi có khung hợp lệ, chúng thay thế toàn bộ tường tự nhận từ nét vẽ.
    """
    budget = _Budget()
    doc, recovered = _load(path)
    msp = doc.modelspace()
    entities = _read_entities(msp, max_entities)
    if recovered and not entities:
        raise DxfError(
            "File DXF có lỗi cấu trúc và không đọc được thực thể nào. Hãy xuất lại file DXF từ AutoCAD."
        )
    warnings: list[dict] = []
    if recovered:
        warnings.append(_warn("file_recovered",
                              "File DXF có lỗi cấu trúc, đã đọc ở chế độ phục hồi. Kiểm tra lại kết quả.",
                              "warning", None))
    wall_inserts = sum(1 for e in entities if e.dxftype() == "INSERT" and _has(_layer(e), WALL_KEYS))
    window_boxes: list = []
    raw_entities = entities  # thiết bị ELV đọc từ thực thể gốc, trước khi bung block
    entities, unreadable_blocks = _flatten(entities, windows=window_boxes)
    if unreadable_blocks:
        warnings.append(_warn("blocks_unreadable",
                              f"{unreadable_blocks} block không đọc được nên bị bỏ qua. Kiểm tra lại mặt bằng.",
                              "info", None))

    declared_code = doc.header.get("$INSUNITS", 0)
    units = resolve_units(declared_code, _raw_extent(entities), _raw_dim_values(entities))
    factor = units.factor
    units_assumed = units.assumed
    _warn_units(units, declared_code, warnings)

    items = _collect(entities, factor, warnings, budget)
    if not wall_boxes and wall_inserts:
        wall_length = factor * sum(
            _entity_length(e) for e in entities
            if e.dxftype() in ("LINE", "LWPOLYLINE", "POLYLINE") and _has(_layer(e), WALL_KEYS)
        )
        if wall_length < MIN_WALL_LAYER_LENGTH_MM:
            warnings.append(_warn(
                "aec_walls_missing",
                f"Lớp tường có {wall_inserts} block nhưng bên trong không có nét tường. Nếu bản vẽ dùng tường "
                "AutoCAD Architecture (AEC), file DXF không ghi loại tường này nên tường bị thiếu. Hãy xuất DXF "
                "sau khi chuyển tường thành nét thường (Export to AutoCAD), hoặc đọc tường từ AutoCAD bằng "
                "tools/read_autocad_walls.py rồi đính kèm.",
                "warning", None,
            ))
    if wall_boxes:
        rects, skipped = clean_boxes(wall_boxes)
        if rects and not _walls_match_labels(rects, items.texts):
            warnings.append(_warn(
                "walls_mismatch",
                "Khung tường lấy từ AutoCAD không trùng với vị trí các nhãn phòng trong file DXF (có thể AutoCAD "
                "đang mở bản vẽ khác). Bỏ qua tường này.", "warning", None,
            ))
            rects = []
        if rects:
            items.walls = [_rect_wall(r) for r in rects]
            warnings.append(_warn(
                "walls_from_autocad",
                f"{len(rects)} tường lấy từ AutoCAD (tường AEC), thay cho tường tự nhận từ nét vẽ."
                + (f" Bỏ {skipped} khung quá dày hoặc quá mỏng (tường xiên hoặc cong?)." if skipped else ""),
                "info", None,
            ))
    items.walls.extend(items.glass_walls)  # vách kính vẽ bằng polyline mỏng, kể cả khi tường đã lấy từ AutoCAD
    items.windows = [((c[0] * factor, c[1] * factor), w * factor) for c, w in window_boxes]
    floors = _build_floors(items, warnings)

    plan_floors = []
    for index, floor in enumerate(floors, start=1):
        budget.check_time()
        plan_floors.append(_build_floor(index, floor, floors, warnings, budget))
    if units.status != "khai_bao":
        _require_confirmation(plan_floors)
    elv, riser_by_floor, elv_warnings = elv_layout.build(
        elv_layout.collect(raw_entities, factor),
        [{"id": pf["id"], "bbox": fl.bbox} for pf, fl in zip(plan_floors, floors)],
        plan_floors,
    )
    for pf in plan_floors:
        pf["risers"] = riser_by_floor.get(pf["id"], [])
    warnings.extend(elv_warnings)
    _check_output_limits(plan_floors)
    if not any(f["rooms"] for f in plan_floors):
        warnings.append(_warn("no_rooms", "Không tìm thấy nhãn phòng có thể đọc được trong bản vẽ.",
                              "warning", None))
    if not plan_floors:
        plan_floors = [_empty_floor()]

    plan = {
        "schema_version": "1.0",
        "project": {
            "id": "BV-" + uuid.uuid4().hex[:10],
            "name": "Bản vẽ DXF",
            "unit": "mm",
            "ceiling_height_mm": 3000,
            "north_deg": 0,
            "source": {"kind": "ban_ve_that", "note": "Đọc tự động từ file DXF, cần kiểm tra lại."},
            "assumed_fields": ["ceiling_height_mm", "north_deg"],
        },
        "floors": plan_floors,
    }
    result = {
        "plan": plan,
        "warnings": cap_warnings(warnings),
        "scale": {"mm_per_px": factor, "samples": 0, "spread": 0.0, "assumed": units_assumed},
    }
    if elv is not None:
        result["elv_layout"] = elv
    return result


# ---------------------------------------------------------------- đọc file
def _has_dxf_signature(path: Path) -> bool:
    """DXF dạng văn bản phải có dòng '0 / SECTION' và phần HEADER (có $ACADVER)."""
    with open(path, "rb") as fh:
        head = fh.read(DXF_HEAD_BYTES)
    return bool(_SECTION_RE.search(head)) and (b"$ACADVER" in head or b"HEADER" in head)


def _load(path: Path):
    """Đọc file. Không có chữ ký DXF thì từ chối ngay (không phục hồi). Lỗi cấu trúc thì thử phục hồi."""
    if not _has_dxf_signature(path):
        raise DxfError(
            "Không đọc được file DXF. File không có phần SECTION/HEADER hợp lệ, "
            "không phải DXF dạng văn bản (ASCII)."
        )
    try:
        return ezdxf.readfile(str(path)), False
    except Exception:  # noqa: BLE001 - ezdxf ném nhiều loại lỗi khác nhau
        pass
    try:
        doc, _auditor = recover.readfile(str(path))
    except Exception as exc:  # noqa: BLE001
        raise DxfError(
            "Không đọc được file DXF. File có thể bị hỏng hoặc không phải DXF dạng văn bản (ASCII)."
        ) from exc
    return doc, True


def _read_entities(msp, max_entities: int) -> list:
    """Đọc thực thể bằng iterator, dừng ngay khi vượt giới hạn (không dựng danh sách quá lớn)."""
    entities = []
    for entity in msp:
        entities.append(entity)
        if len(entities) > max_entities:
            raise DxfError(
                f"Bản vẽ có quá nhiều thực thể (tối đa {max_entities:,}). "
                "Hãy xóa bớt nét thừa hoặc xuất lại chỉ các lớp tường, cửa, nhãn."
            )
    return entities


# Layer của đồ đạc, thiết bị, ký hiệu: block trên các layer này không bung ra (chỉ làm phình số nét).
SKIP_BLOCK_LAYER_KEYS = ("furn", "sanr", "lans", "symb", "ceiling", "levl", "tree", "hight", "note",
                         "tiling", "equip", "fixt", "mask", "elev", "rev")
MAX_BLOCK_DEPTH = 5
MAX_FLATTEN_PRIMITIVES = 400_000


def _window_box(entity) -> tuple[tuple[float, float], float] | None:
    """(tâm, bề rộng) nếu block có dạng cửa sổ: hình mỏng, dài vừa phải, tỉ lệ dài/dày lớn. Ngược lại None.

    Chỉ xét nét LINE và LWPOLYLINE (bỏ chú thích LEADER làm phình hình bao). Tọa độ là toạ độ bản vẽ (chưa đổi đơn vị).
    """
    try:
        children = list(entity.virtual_entities())
    except Exception:  # noqa: BLE001 - block hỏng
        return None
    xs: list[float] = []
    ys: list[float] = []
    for child in children:
        kind = child.dxftype()
        if kind == "LINE":
            xs += [child.dxf.start[0], child.dxf.end[0]]
            ys += [child.dxf.start[1], child.dxf.end[1]]
        elif kind == "LWPOLYLINE":
            for x, y in child.get_points(format="xy"):
                xs.append(x)
                ys.append(y)
    if not xs:
        return None
    w, h = max(xs) - min(xs), max(ys) - min(ys)
    thin, long_ = sorted((w, h))
    if thin <= 0 or thin > WINDOW_BLOCK_MAX_THICK_MM or not WINDOW_BLOCK_LEN_MM[0] <= long_ <= WINDOW_BLOCK_LEN_MM[1]:
        return None
    if long_ / thin < WINDOW_BLOCK_MIN_ASPECT:
        return None
    return ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2), long_


def _flatten(entities: list, max_primitives: int = MAX_FLATTEN_PRIMITIVES,
             windows: list | None = None) -> tuple[list, int]:
    """Bung các INSERT (block) đệ quy thành nét thật, giữ tọa độ đã biến đổi. Trả (thực thể, số block không đọc được).

    - Nét ở layer "0" trong block lấy layer của INSERT (quy ước AutoCAD), nên tường vẽ trong block vẫn nằm đúng layer tường.
    - Block trên layer đồ đạc/thiết bị/ký hiệu không được bung. Block có tên cửa giữ nguyên là INSERT
      (logic nhận cửa theo điểm đặt). Block lỗi chỉ bị bỏ qua, không làm hỏng cả bản vẽ.
    """
    logging.getLogger("ezdxf").setLevel(logging.ERROR)  # ezdxf ghi cảnh báo cho dữ liệu bản vẽ riêng của hãng
    out: list = []
    skipped = 0

    def add(entity) -> None:
        out.append(entity)
        if len(out) > max_primitives:
            raise DxfError(TOO_COMPLEX)

    def inherits(child_layer: str, parent_layer: str | None) -> bool:
        """Nét con lấy layer của block cha: khi nét ở layer "0", hoặc khi block cha nằm trên layer tường
        (bản vẽ thật hay để nét tường trong block ở layer khác). Nét cửa và cột giữ layer riêng."""
        if parent_layer is None:
            return False
        if child_layer == "0":
            return True
        return _has(parent_layer, WALL_KEYS) and not _has(child_layer, DOOR_KEYS + COLUMN_KEYS)

    def walk(entity, depth: int, parent_layer: str | None) -> None:
        nonlocal skipped
        if entity.dxftype() != "INSERT":
            if inherits(_layer(entity), parent_layer):
                entity.dxf.layer = parent_layer  # chỉ là bản sao ảo của nét trong block, không đụng file gốc
            add(entity)
            return
        # Thuộc tính (ATTRIB) của block: tên tầng trong khung tên, cao độ. virtual_entities() không trả chúng.
        for attrib in getattr(entity, "attribs", ()):
            if not attrib.is_invisible:
                add(attrib)
        layer = _layer(entity)
        if inherits(layer, parent_layer):
            layer = parent_layer
        if _has(str(entity.dxf.name), DOOR_KEYS):
            add(entity)
            return
        if elv_layout.classify_device(str(entity.dxf.name), layer) is not None:
            return  # block thiết bị ELV (camera, AP, ổ mạng): không bung, nét bên trong không phải tường
        if windows is not None and depth >= 1 and _has(layer, DOOR_KEYS):
            box = _window_box(entity)  # block con mỏng trong block cửa: cửa sổ (không bung ra thành nét)
            if box is not None:
                windows.append(box)
                return
        if depth >= MAX_BLOCK_DEPTH or any(key in _norm(layer) for key in SKIP_BLOCK_LAYER_KEYS):
            return
        try:
            children = list(entity.virtual_entities())
        except Exception:  # noqa: BLE001 - block hỏng, thiếu định nghĩa, tỉ lệ lệch
            skipped += 1
            return
        for child in children:
            walk(child, depth + 1, layer)

    for entity in entities:
        walk(entity, 0, None)
    return out, skipped


def _check_output_limits(plan_floors: list[dict]) -> None:
    for floor in plan_floors:
        for key, limit, label in (
            ("walls", MAX_WALLS, "tường"),
            ("rooms", MAX_ROOMS, "phòng"),
            ("openings", MAX_OPENINGS, "cửa"),
            ("dimensions", MAX_DIMENSIONS, "kích thước"),
            ("stairs", MAX_STAIRS, "cầu thang"),
        ):
            if len(floor.get(key, [])) > limit:
                raise DxfError(
                    f"Bản vẽ có quá nhiều {label} trong một tầng (tối đa {limit:,}). "
                    "Hãy tách bản vẽ theo tầng."
                )


def _layer(entity) -> str:
    return getattr(entity.dxf, "layer", "0") or "0"


def _norm(text: str) -> str:
    return fold(text).replace("_", " ").replace("-", " ")


def _has(layer: str, keys: tuple[str, ...]) -> bool:
    folded = _norm(layer)
    return any(key in folded for key in keys)


MIN_POINTS_FOR_TRIM = 50  # ít điểm hơn thì không cắt ngoại lai (không đủ dữ liệu để phân biệt)
TRIM_FRACTION = 0.01  # bỏ 1% điểm xa nhất mỗi phía: vài nét lạc xa (mũi tên Bắc đặt nhầm chỗ) không làm lệch phạm vi


def _robust_span(values: list[float]) -> float:
    values = sorted(values)
    if len(values) < MIN_POINTS_FOR_TRIM:
        return values[-1] - values[0]
    cut = max(1, int(len(values) * TRIM_FRACTION))
    return values[-cut - 1] - values[cut]


def _raw_extent(entities) -> float:
    """Phạm vi bản vẽ theo đơn vị gốc, bỏ qua vài nét lạc rất xa."""
    xs: list[float] = []
    ys: list[float] = []
    for e in entities:
        kind = e.dxftype()
        if kind == "LINE":
            pts = [e.dxf.start, e.dxf.end]
        elif kind == "LWPOLYLINE":
            pts = [(x, y) for x, y, *_ in e.get_points(format="xyseb")]
        else:
            continue
        for p in pts:
            xs.append(float(p[0]))
            ys.append(float(p[1]))
    if not xs:
        return 0.0
    return max(_robust_span(xs), _robust_span(ys))


MIN_WALL_LAYER_LENGTH_MM = 2000.0  # tổng chiều dài nét ở layer tường tối thiểu để tin tên layer


def _entity_length(e) -> float:
    """Tổng chiều dài nét của LINE hoặc polyline, theo đơn vị gốc. Loại khác trả 0."""
    kind = e.dxftype()
    try:
        if kind == "LINE":
            s, t = e.dxf.start, e.dxf.end
            return math.dist((float(s[0]), float(s[1])), (float(t[0]), float(t[1])))
        if kind == "LWPOLYLINE":
            pts = [(float(x), float(y)) for x, y in e.get_points(format="xy")]
        elif kind == "POLYLINE":
            pts = [(float(v.dxf.location[0]), float(v.dxf.location[1])) for v in e.vertices]
        else:
            return 0.0
    except Exception:  # noqa: BLE001 - nét lỗi thì coi như không có
        return 0.0
    closed = bool(getattr(e, "closed", False) or getattr(e, "is_closed", False))
    pairs = list(zip(pts, pts[1:])) + ([(pts[-1], pts[0])] if closed and len(pts) > 2 else [])
    return sum(math.dist(a, b) for a, b in pairs)


MAX_DIM_SAMPLES = 500  # chỉ cần vài trăm số đo để lấy trung vị đơn vị


def _raw_dim_values(entities) -> list[float]:
    """Giá trị các DIMENSION theo đơn vị của bản vẽ (chưa quy đổi), dùng để kiểm tra chéo đơn vị."""
    values: list[float] = []
    for e in entities:
        if e.dxftype() != "DIMENSION":
            continue
        try:
            value = float(e.get_measurement())
        except Exception:  # noqa: BLE001 - kích thước lỗi hoặc không phải kích thước thẳng thì bỏ qua
            continue
        if value > 0:
            values.append(value)
            if len(values) >= MAX_DIM_SAMPLES:
                break
    return values


def _warn_units(units: UnitsResolution, declared_code, warnings: list[dict]) -> None:
    used = FACTOR_NAMES.get(units.factor, "milimét")
    declared = FACTOR_NAMES.get(units.declared_factor, "không rõ") if units.declared_factor else "không rõ"
    if units.status == "sua_lai":
        warnings.append(_warn(
            "units_corrected",
            f"Bản vẽ khai báo đơn vị {declared} (INSUNITS = {declared_code}) nhưng số đo kích thước và phạm vi "
            f"bản vẽ chỉ hợp lý nếu là {used}. Đã dùng {used}. Cần xác nhận. "
            "Nên đặt lại đơn vị bản vẽ (lệnh UNITS hoặc INSUNITS) rồi xuất lại DXF.",
            "warning", None,
        ))
    elif units.status == "nghi_ngo":
        warnings.append(_warn(
            "units_suspect",
            f"Đơn vị khai báo {declared} (INSUNITS = {declared_code}) cho số đo bất thường và không có đơn vị "
            "nào khác hợp lý hơn. Kiểm tra tỉ lệ ở bước 2 (hiệu chỉnh bằng số đo đã biết).",
            "warning", None,
        ))
    elif units.status == "doan":
        warnings.append(_warn(
            "units_guessed",
            f"Bản vẽ không ghi đơn vị (INSUNITS = {declared_code}). Đoán đơn vị là {used} theo số đo và "
            "kích thước bản vẽ. Cần xác nhận.",
            "warning", None,
        ))


def _require_confirmation(plan_floors: list[dict]) -> None:
    """Đơn vị là giả định: mọi phòng và tường đều cần người dùng xác nhận."""
    for floor in plan_floors:
        for key in ("rooms", "walls"):
            for item in floor.get(key, []):
                item["needs_confirmation"] = True


def _pt(p, factor: float) -> tuple[float, float]:
    return (float(p[0]) * factor, float(p[1]) * factor)


def _dim_endpoints(value: float, p1: tuple[float, float], p2: tuple[float, float]) -> tuple:
    """Hai đầu vẽ của kích thước thẳng. Kích thước ngang/đứng có hai điểm đo lệch nhau theo phương kia
    (điểm đo nằm ở hai cao độ/vị trí khác nhau); nối thẳng hai điểm đó ra đường chéo sai. Khi giá trị khớp độ
    chênh theo một trục mà không khớp đường chéo thì chiếu về trục đó."""
    dx, dy = abs(p2[0] - p1[0]), abs(p2[1] - p1[1])
    tol = 1.0
    if min(dx, dy) <= tol:
        return p1, p2  # đã thẳng trục
    if abs(dy - value) <= tol:
        return p1, (p1[0], p2[1])
    if abs(dx - value) <= tol:
        return p1, (p2[0], p1[1])
    return p1, p2  # kích thước xiên đúng nghĩa (giá trị = đường chéo)


def _collect(entities, factor: float, warnings: list[dict], budget: _Budget) -> _Items:
    items = _Items()
    # Layer tường chỉ được tin khi có đủ hình tường. Vài nét nhỏ (cột, chi tiết) ở layer WALL không đủ để loại
    # hết tường vẽ ở layer khác (bản vẽ thật hay đặt tường ở layer 0 hoặc layer tự đặt).
    wall_layer_length = sum(
        _entity_length(e) for e in entities
        if e.dxftype() in ("LINE", "LWPOLYLINE", "POLYLINE") and _has(_layer(e), WALL_KEYS)
    ) * factor
    has_wall_layer = wall_layer_length >= MIN_WALL_LAYER_LENGTH_MM

    def is_wall(layer: str) -> bool:
        if has_wall_layer:
            return _has(layer, WALL_KEYS)
        return not _has(layer, EXCLUDE_KEYS)

    wall_polys_not_rect = 0
    walls_by_shape = 0
    thin_door_rects: list[tuple[tuple[float, float, float, float], list]] = []
    for n, e in enumerate(entities):
        if n % 2000 == 0:
            budget.check_time()
        budget.take(primitives=1)
        kind = e.dxftype()
        layer = _layer(e)
        if kind in ("LWPOLYLINE", "POLYLINE"):
            if kind == "LWPOLYLINE":
                pts = [_pt(p, factor) for p in e.get_points(format="xy")]
                closed = bool(e.closed)
            else:
                pts = [_pt(v.dxf.location, factor) for v in e.vertices]
                closed = bool(e.is_closed)
            budget.take(vertices=len(pts))
            if len(pts) < 2:
                continue
            if _has(layer, AXIS_KEYS):
                if not closed and len(pts) == 2 and _axis_dir(pts[0], pts[1]):
                    items.axis_lines.append((pts[0], pts[1]))
            elif _has(layer, DOOR_KEYS):
                rect = _axis_rect(pts) if closed and len(pts) == 4 else None
                if rect is not None and min(rect[2] - rect[0], rect[3] - rect[1]) <= GLASS_MAX_THICKNESS_MM:
                    thin_door_rects.append((rect, pts))  # cánh cửa hay vách kính: phân loại sau khi biết các cung cửa
                else:
                    for a, b in zip(pts, pts[1:] + (pts[:1] if closed else [])):
                        items.door_lines.append((a, b))
            elif _has(layer, STAIR_KEYS) and closed and len(pts) >= 3:
                items.stair_polys.append(pts)
            elif _has(layer, SITE_KEYS) and closed and len(pts) >= 3:
                items.site_polys.append(pts)
            elif _has(layer, COLUMN_KEYS):
                if closed and len(pts) >= 3:
                    items.columns.append(pts)
            elif not is_wall(layer):
                rect = _axis_rect(pts) if closed and len(pts) >= 4 and not _has(layer, SHAPE_SKIP_KEYS) else None
                if rect is not None and _wall_like(rect):
                    items.walls.append(_rect_wall(rect))
                    walls_by_shape += 1
            else:
                if closed and len(pts) >= 3:
                    rect = _axis_rect(pts)
                    if rect is None:
                        wall_polys_not_rect += 1
                        items.walls.append(_Wall(None, None, _min_span(pts), poly=pts))
                    else:
                        items.walls.append(_rect_wall(rect))
                elif len(pts) == 2:
                    items.line_walls.append((pts[0], pts[1]))
        elif kind == "LINE":
            a = _pt(e.dxf.start, factor)
            b = _pt(e.dxf.end, factor)
            if _has(layer, AXIS_KEYS):
                if _axis_dir(a, b):
                    items.axis_lines.append((a, b))
            elif _has(layer, DOOR_KEYS):
                items.door_lines.append((a, b))
            elif is_wall(layer) and not _has(layer, SITE_KEYS + STAIR_KEYS):
                items.line_walls.append((a, b))
        elif kind == "ARC":
            if _has(layer, DOOR_KEYS):
                c = _pt(e.dxf.center, factor)
                items.door_arcs.append((c, float(e.dxf.radius) * factor,
                                        float(e.dxf.start_angle), float(e.dxf.end_angle)))
        elif kind == "INSERT":
            if _has(str(e.dxf.name), DOOR_KEYS):
                items.door_blocks.append((str(e.dxf.name), _pt(e.dxf.insert, factor)))
        elif kind in ("TEXT", "ATTRIB"):
            _align, p1, p2 = e.get_placement()
            pos = p2 or p1
            items.texts.append((str(e.dxf.text), float(pos[0]) * factor, float(pos[1]) * factor,
                                float(e.dxf.height) * factor))
        elif kind == "MTEXT":
            pos = _pt(e.dxf.insert, factor)
            # Xuống dòng trong MTEXT ("PHÒNG ĂN\PVIP") đổi thành dấu cách, không dính chữ.
            text = e.plain_text().replace("\r", " ").replace("\n", " ")
            items.texts.append((text, pos[0], pos[1], float(e.dxf.char_height) * factor))
        elif kind == "DIMENSION":
            try:
                value = float(e.get_measurement()) * factor
            except Exception:  # noqa: BLE001 - kích thước lỗi thì bỏ qua
                continue
            p1 = getattr(e.dxf, "defpoint2", None)
            p2 = getattr(e.dxf, "defpoint3", None)
            if value > 0 and p1 is not None and p2 is not None:
                items.dims.append((value, *_dim_endpoints(value, _pt(p1, factor), _pt(p2, factor))))

    hinges = [(arc[0], arc[1]) for arc in items.door_arcs]  # (tâm bản lề, bán kính = bề rộng cánh)
    glass = 0
    for rect, pts in thin_door_rects:
        x0, y0, x1, y1 = rect
        horizontal = (x1 - x0) >= (y1 - y0)
        length = max(x1 - x0, y1 - y0)
        ends = [(x0, (y0 + y1) / 2), (x1, (y0 + y1) / 2)] if horizontal else [((x0 + x1) / 2, y0), ((x0 + x1) / 2, y1)]
        # Cánh cửa: một đầu ở bản lề VÀ dài bằng bán kính cung. Vách kính cũng có thể kết thúc ở bản lề (cửa gắn vào
        # đầu vách) nhưng dài hơn bán kính nhiều.
        is_leaf = any(
            math.hypot(e[0] - h[0], e[1] - h[1]) <= ENDPOINT_TOL_MM and abs(length - radius) <= max(30.0, 0.1 * radius)
            for e in ends for h, radius in hinges
        )
        if not is_leaf and length >= GLASS_MIN_LEN_MM:
            wall = _rect_wall(rect)
            wall.material = "vach_nhe"
            wall.assumed_thickness = True
            items.glass_walls.append(wall)
            glass += 1
        else:  # cánh cửa hoặc mảnh ngắn: giữ như nét cửa
            for a, b in zip(pts, pts[1:] + pts[:1]):
                items.door_lines.append((a, b))
    if glass:
        warnings.append(_warn(
            "glass_walls",
            f"{glass} vách kính (polyline mỏng trên lớp cửa) được dựng thành tường vật liệu vach_nhe. "
            "Kiểm tra lại đúng là vách kính.",
            "info", None,
        ))
    if walls_by_shape:
        warnings.append(_warn(
            "walls_by_shape",
            f"{walls_by_shape} tường nhận theo hình dạng (hình chữ nhật dày {SHAPE_WALL_MIN_MM:g}–"
            f"{SHAPE_WALL_MAX_MM:g} mm) trên layer không phải layer tường. Kiểm tra lại mặt bằng.",
            "info", None,
        ))
    if wall_polys_not_rect:
        warnings.append(_warn(
            "wall_not_rect",
            f"{wall_polys_not_rect} tường có hình dạng không phải chữ nhật: "
            "chỉ dùng để nhận diện phòng, không đưa vào danh sách tường.",
            "info", None,
        ))
    items.line_walls = _pair_lines(items.line_walls, items)
    return items


def _axis_rect(pts):
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    corners = {(round(x, 3), round(y, 3)) for x, y in pts}
    expected = {(round(x0, 3), round(y0, 3)), (round(x1, 3), round(y0, 3)),
                (round(x1, 3), round(y1, 3)), (round(x0, 3), round(y1, 3))}
    if corners <= expected and len(corners) == 4:
        return x0, y0, x1, y1
    return None


def _axis_dir(a, b) -> str | None:
    """'x' cho trục đứng (cho giá trị x), 'y' cho trục ngang; None nếu nét xiên hoặc ngắn hơn AXIS_MIN_LEN_MM."""
    dx, dy = abs(b[0] - a[0]), abs(b[1] - a[1])
    if dx <= 1.0 and dy >= AXIS_MIN_LEN_MM:
        return "x"
    if dy <= 1.0 and dx >= AXIS_MIN_LEN_MM:
        return "y"
    return None


def _merge_values(values: list[float], tol: float) -> list[float]:
    out: list[float] = []
    for v in sorted(values):
        if out and v - out[-1] <= tol:
            continue
        out.append(v)
    return out


def _wall_like(rect) -> bool:
    """Hình chữ nhật có dáng tường: mỏng (dày trong khoảng cho phép) và đủ dài."""
    x0, y0, x1, y1 = rect
    thin, long_side = sorted((x1 - x0, y1 - y0))
    return SHAPE_WALL_MIN_MM <= thin <= SHAPE_WALL_MAX_MM and long_side >= SHAPE_WALL_MIN_LEN_MM


def _min_span(pts) -> float:
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return max(min(max(xs) - min(xs), max(ys) - min(ys)), 1.0)


def _rect_wall(rect) -> _Wall:
    x0, y0, x1, y1 = rect
    poly = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    w, h = x1 - x0, y1 - y0
    if w >= h:
        yc = (y0 + y1) / 2
        return _Wall((x0, yc), (x1, yc), h, poly=poly)
    xc = (x0 + x1) / 2
    return _Wall((xc, y0), (xc, y1), w, poly=poly)


def _pair_lines(lines, items: _Items):
    """Ghép cặp nét song song (cùng hướng, cách 50-600 mm, chồng lấn) thành tường có độ dày.

    Nét không ghép được thành tường đơn với độ dày mặc định (giả định). Trả danh sách đã xử lý
    trong items.walls và trả danh sách rỗng cho phần đã xử lý xong. Mỗi nét chỉ so với tối đa
    MAX_PAIR_SCAN nét kế tiếp (chặn độ phức tạp bậc hai).
    """
    horiz, vert, other = [], [], []
    for a, b in lines:
        if abs(a[1] - b[1]) <= 1.0:
            horiz.append((a, b))
        elif abs(a[0] - b[0]) <= 1.0:
            vert.append((a, b))
        else:
            other.append((a, b))

    for group, horizontal in ((horiz, True), (vert, False)):
        used = [False] * len(group)
        coord = (lambda p: p[1]) if horizontal else (lambda p: p[0])
        along = (lambda p: p[0]) if horizontal else (lambda p: p[1])
        for i, (a, b) in enumerate(group):
            if used[i]:
                continue
            best = None
            for j in range(i + 1, min(len(group), i + 1 + MAX_PAIR_SCAN)):
                if used[j]:
                    continue
                c, d = group[j]
                gap = abs(coord(a) - coord(c))
                if not PAIR_MIN_MM <= gap <= PAIR_MAX_MM:
                    continue
                lo = max(min(along(a), along(b)), min(along(c), along(d)))
                hi = min(max(along(a), along(b)), max(along(c), along(d)))
                if hi - lo <= 0:
                    continue
                if best is None or gap < best[0]:
                    best = (gap, j, lo, hi)
            if best is None:
                continue
            gap, j, lo, hi = best
            used[i] = used[j] = True
            cm = (coord(a) + coord(group[j][0])) / 2
            p1, p2 = ((lo, cm), (hi, cm)) if horizontal else ((cm, lo), (cm, hi))
            items.walls.append(_Wall(p1, p2, gap))
        for i, (a, b) in enumerate(group):
            if not used[i]:
                _append_single(items, a, b)
    for a, b in other:
        _append_single(items, a, b)
    return []


def _append_single(items: _Items, a, b) -> None:
    items.walls.append(_Wall(a, b, DEFAULT_WALL_MM, assumed_thickness=True))


# ---------------------------------------------------------------- hình học nhỏ
def _seg_dist(p, a, b) -> float:
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    if L2 == 0:
        return math.hypot(p[0] - ax, p[1] - ay)
    t = max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / L2))
    return math.hypot(p[0] - (ax + t * dx), p[1] - (ay + t * dy))


def _point_in_poly(x, y, poly) -> bool:
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-12) + xi:
            inside = not inside
        j = i
    return inside


def _angle_diff(a: float, b: float) -> float:
    return abs((a - b + 180.0) % 360.0 - 180.0)


def _closure_segments(items: _Items):
    """Đoạn đóng cửa cho mỗi cung cửa: từ tâm bản lề tới đầu cung ở vị trí cửa đóng (trên tường).

    Vị trí đóng là đầu cung có góc lệch 90° so với hướng cánh cửa (cánh vuông góc với tường).
    Không tìm được cánh cửa gần tâm thì bỏ qua và ghi cảnh báo.
    """
    ends = _Buckets(ENDPOINT_TOL_MM)
    for index, (a, b) in enumerate(items.door_lines):
        ends.add_box((a[0], a[1], a[0], a[1]), index)
        ends.add_box((b[0], b[1], b[0], b[1]), index)
    results = []
    for center, radius, a0, a1 in items.door_arcs:
        leaf_angle = None
        for index in ends.near(center[0], center[1], ENDPOINT_TOL_MM):
            a, b = items.door_lines[index]
            for u, v in ((a, b), (b, a)):
                if math.hypot(u[0] - center[0], u[1] - center[1]) <= ENDPOINT_TOL_MM:
                    if math.hypot(v[0] - center[0], v[1] - center[1]) > ENDPOINT_TOL_MM:
                        leaf_angle = math.degrees(math.atan2(v[1] - center[1], v[0] - center[0]))
                        break
            if leaf_angle is not None:
                break
        if leaf_angle is None:
            results.append((center, radius, None))
            continue
        best = min((a0 % 360.0, a1 % 360.0), key=lambda ang: abs(_angle_diff(ang, leaf_angle) - 90.0))
        rad = math.radians(best)
        end = (center[0] + radius * math.cos(rad), center[1] + radius * math.sin(rad))
        results.append((center, radius, (center, end)))
    return results


# ---------------------------------------------------------------- tầng
@dataclass
class _Floor:
    walls: list[_Wall]
    texts: list[tuple[str, float, float, float]]
    site_polys: list[list[tuple[float, float]]]
    stair_polys: list[list[tuple[float, float]]]
    dims: list[tuple[float, tuple[float, float], tuple[float, float]]]
    door_arcs: list[tuple]
    door_lines: list[tuple]
    door_blocks: list[tuple[str, tuple[float, float]]]
    bbox: tuple[float, float, float, float]
    name: str | None = None
    elevation: float | None = None
    elevation_from_storey: bool = False  # cao độ giả định = tầng dưới + chiều cao tầng điển hình
    columns: list[list[tuple[float, float]]] = field(default_factory=list)
    axes_x: list[float] = field(default_factory=list)  # trục đứng (giá trị x, mm)
    axes_y: list[float] = field(default_factory=list)  # trục ngang (giá trị y, mm)
    windows: list[tuple[tuple[float, float], float]] = field(default_factory=list)


def _bbox_of(points, boxes=()) -> tuple[float, float, float, float]:
    xs = [p[0] for p in points] + [b[0] for b in boxes] + [b[2] for b in boxes]
    ys = [p[1] for p in points] + [b[1] for b in boxes] + [b[3] for b in boxes]
    return min(xs), min(ys), max(xs), max(ys)


def _gap(a, b) -> float:
    dx = max(b[0] - a[2], a[0] - b[2], 0.0)
    dy = max(b[1] - a[3], a[1] - b[3], 0.0)
    return math.hypot(dx, dy)


def _cluster_boxes(boxes: list[tuple[float, float, float, float]]) -> list[int]:
    """Gán nhóm cho các hình chữ nhật: hai hình cách nhau không quá JOIN_GAP_MM thì cùng nhóm."""
    parent = list(range(len(boxes)))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    buckets: dict[tuple[int, int], list[int]] = {}
    for idx, bb in enumerate(boxes):
        i0 = math.floor((bb[0] - JOIN_GAP_MM) / JOIN_GAP_MM)
        i1 = math.floor((bb[2] + JOIN_GAP_MM) / JOIN_GAP_MM)
        j0 = math.floor((bb[1] - JOIN_GAP_MM) / JOIN_GAP_MM)
        j1 = math.floor((bb[3] + JOIN_GAP_MM) / JOIN_GAP_MM)
        for i in range(i0, i1 + 1):
            for j in range(j0, j1 + 1):
                for other in buckets.get((i, j), ()):
                    if _gap(boxes[idx], boxes[other]) <= JOIN_GAP_MM:
                        parent[find(idx)] = find(other)
                buckets.setdefault((i, j), []).append(idx)
    roots: dict[int, int] = {}
    return [roots.setdefault(find(i), len(roots)) for i in range(len(boxes))]


def _merge_by_titles(groups: dict[int, list[int]], boxes, texts, warnings: list[dict]) -> dict[int, list[int]]:
    """Gom các cụm tường theo khung tên tầng ("MẶT BẰNG TẦNG 1", "TẦNG 2"...) khi có từ 2 tên tầng khác nhau.

    Tường thưa (mặt bằng mở, vách kính) làm cụm tường bị vỡ vụn. Mỗi cụm được gán cho tên tầng gần nhất,
    ưu tiên khoảng cách ngang (khung tên thường đặt ngay dưới hình). Cụm cách mọi khung tên quá
    TITLE_REACH_MM theo phương ngang là nét lạc ngoài hình: bỏ ra và cảnh báo. Không có đủ tên tầng thì giữ nguyên.
    """
    titles: dict[str, tuple[float, float]] = {}
    for text, x, y, _h in texts:
        m = _TITLE_RE.search(_norm(text))
        if m and m.group(1) not in titles:
            titles[m.group(1)] = (x, y)
    if len(titles) < 2 or len(groups) <= len(titles):
        return groups

    def score(members: list[int], at: tuple[float, float]) -> tuple[float, float]:
        x0, y0, x1, y1 = _bbox_of([], [boxes[i] for i in members])
        dx = max(x0 - at[0], 0.0, at[0] - x1)
        dy = max(y0 - at[1], 0.0, at[1] - y1)
        return dx, dy

    merged: dict[int, list[int]] = {}
    keys = sorted(titles)
    stray = 0
    for members in groups.values():
        best = min(range(len(keys)), key=lambda k: score(members, titles[keys[k]]))
        if score(members, titles[keys[best]])[0] > TITLE_REACH_MM:
            stray += len(members)
            continue
        merged.setdefault(best, []).extend(members)
    if stray:
        warnings.append(_warn("stray_walls",
                              f"Bỏ qua {stray} nét tường nằm xa mọi khung tên tầng (nét lạc ngoài hình).",
                              "info", None))
    return merged or groups


def _build_floors(items: _Items, warnings: list[dict]) -> list[_Floor]:
    if not items.walls:
        return []
    boxes = [w.bbox() for w in items.walls]
    labels = _cluster_boxes(boxes)
    groups: dict[int, list[int]] = {}
    for idx, label in enumerate(labels):
        groups.setdefault(label, []).append(idx)
    groups = _merge_by_titles(groups, boxes, items.texts, warnings)

    floors: list[_Floor] = []
    for members in groups.values():
        walls = [items.walls[i] for i in members]
        bbox = _bbox_of([], [w.bbox() for w in walls])
        floors.append(_Floor(walls, [], [], [], [], [], [], [], bbox))
    floors.sort(key=lambda f: (f.bbox[0], f.bbox[1]))

    def nearest(point_box) -> _Floor:
        return min(floors, key=lambda f: _gap(point_box, f.bbox))

    for text in items.texts:
        floor = nearest((text[1], text[2], text[1], text[2]))
        floor.texts.append(text)
        norm = _norm(text[0])
        if floor.name is None and _TITLE_RE.search(norm):
            floor.name = f"Tầng {_TITLE_RE.search(norm).group(1)}"
            elev = _ELEV_RE.search(norm)
            if elev:
                floor.elevation = float(elev.group(1))
    # Cao độ từ ký hiệu "+0.250" (m) khi tên tầng không ghi cao độ. Lấy ký hiệu đầu tiên của mỗi tầng.
    for text in items.texts:
        level = _LEVEL_RE.match(text[0])
        if level:
            point = (text[1], text[2], text[1], text[2])
            floor = nearest(point)
            if _gap(point, floor.bbox) > DOOR_FLOOR_REACH_MM:
                continue  # ký hiệu cao độ ở bản vẽ chi tiết/mặt cắt ngoài mặt bằng, không thuộc tầng nào
            if floor.elevation is None:
                floor.elevation = float(level.group(1).replace(",", ".")) * 1000.0
    # Tầng không có ký hiệu cao độ: giả định cao hơn tầng dưới một chiều cao tầng điển hình (có cảnh báo, cần xác nhận).
    for lower, upper in zip(floors, floors[1:]):
        if upper.elevation is None:
            # Tầng dưới cũng không có cao độ thì lấy 0 (đúng như đặt ở _build_floor): hai tầng không thể cùng cao độ,
            # nếu không đoạn dây đứng giữa hai tầng bằng 0.
            base = lower.elevation if lower.elevation is not None else 0.0
            upper.elevation = base + ASSUMED_STOREY_HEIGHT_MM
            upper.elevation_from_storey = True
    for poly in items.columns:
        nearest(_bbox_of(poly)).columns.append(poly)
    for a, b in items.axis_lines:
        floor = nearest((min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])))
        if _axis_dir(a, b) == "x":
            floor.axes_x.append(a[0])
        else:
            floor.axes_y.append(a[1])
    for floor in floors:
        floor.axes_x = _merge_values(floor.axes_x, AXIS_MERGE_MM)
        floor.axes_y = _merge_values(floor.axes_y, AXIS_MERGE_MM)
    for poly in items.site_polys:
        nearest(_bbox_of(poly)).site_polys.append(poly)
    for poly in items.stair_polys:
        nearest(_bbox_of(poly)).stair_polys.append(poly)
    for value, p1, p2 in items.dims:
        dim_box = (min(p1[0], p2[0]), min(p1[1], p2[1]), max(p1[0], p2[0]), max(p1[1], p2[1]))
        floor = nearest(dim_box)
        if any(_gap((p[0], p[1], p[0], p[1]), floor.bbox) > DIM_FLOOR_REACH_MM for p in (p1, p2)):
            continue  # kích thước của bản vẽ chi tiết ngoài mặt bằng: không vẽ, tránh đường chéo dài
        floor.dims.append((value, p1, p2))
    outside = 0

    def floor_of(box) -> _Floor | None:
        """Tầng gần nhất, hoặc None khi xa mọi tầng quá DOOR_FLOOR_REACH_MM (bản vẽ chi tiết ngoài mặt bằng)."""
        nonlocal outside
        floor = nearest(box)
        if _gap(box, floor.bbox) > DOOR_FLOOR_REACH_MM:
            outside += 1
            return None
        return floor

    for arc in items.door_arcs:
        floor = floor_of((arc[0][0], arc[0][1], arc[0][0], arc[0][1]))
        if floor is not None:
            floor.door_arcs.append(arc)
    for line in items.door_lines:
        box = (min(line[0][0], line[1][0]), min(line[0][1], line[1][1]),
               max(line[0][0], line[1][0]), max(line[0][1], line[1][1]))
        floor = floor_of(box)
        if floor is not None:
            floor.door_lines.append(line)
    for block in items.door_blocks:
        floor = floor_of((block[1][0], block[1][1], block[1][0], block[1][1]))
        if floor is not None:
            floor.door_blocks.append(block)
    for window in items.windows:
        floor = floor_of((window[0][0], window[0][1], window[0][0], window[0][1]))
        if floor is not None:
            floor.windows.append(window)
    if outside:
        warnings.append(_warn(
            "door_outside_floor",
            f"Bỏ {outside} cung, nét cửa hoặc cửa sổ nằm xa mọi mặt bằng (thường là bản vẽ chi tiết đặt ngoài).",
            "info", None,
        ))
    return floors


def _build_floor(index: int, floor: _Floor, all_floors: list[_Floor], warnings: list[dict],
                 budget: _Budget) -> dict:
    fid = f"F{index}"
    elevation_assumed = floor.elevation is None or floor.elevation_from_storey
    elevation = floor.elevation if floor.elevation is not None else 0.0
    name = floor.name or f"Tầng {index}"
    if elevation_assumed:
        how = (f"đặt bằng tầng dưới cộng {ASSUMED_STOREY_HEIGHT_MM:.0f} mm (giả định)" if floor.elevation_from_storey
               else "đặt 0 mm (giả định)")
        warnings.append(_warn("elevation_assumed", f"{name}: không đọc được cao độ, {how}.", "info", fid))

    grid = _Grid(floor, budget)
    doors = _closure_segments_for(floor)
    for seg in doors:
        if seg[2] is None:
            warnings.append(_warn("door_unclosed",
                                  "Có cung cửa không tìm được cánh cửa để xác định vị trí đóng.",
                                  "info", fid))
    barriers = _barrier_lines(floor)
    grid.block_segments(barriers)
    grid.block_segments([seg[2] for seg in doors if seg[2] is not None])
    grid.rasterize_walls()
    grid.block_segments(_window_closures(floor))
    for poly in floor.columns:  # cột chặn loang phòng, không đưa vào danh sách tường
        grid._fill_poly(poly, 0.0)
    rooms = grid.rooms_for_texts(floor, fid, warnings)
    rooms = [grid.finish(room) if "_id" in room else room for room in rooms]

    plan_walls = _plan_walls(fid, floor.walls, warnings)
    room_out = []
    for seq, room in enumerate(rooms, start=1):
        room_out.append({
            "id": f"R-{fid}-{seq:02d}",
            "name": room["name"],
            "type": _room_type(room),
            "polygon": room["polygon"],
            "area_m2": round(room["area_m2"], 2),
            "confidence": room["confidence"],
            "needs_confirmation": room["needs_confirmation"],
            "assumed_fields": room["assumed_fields"],
        })

    openings = _openings(fid, floor, doors, plan_walls, warnings, barriers)
    dims = [
        {"id": f"D-{fid}-{seq:02d}", "p1": _p(p1), "p2": _p(p2), "value_mm": round(value, 1),
         "read": True, "confidence": 0.9, "assumed_fields": []}
        for seq, (value, p1, p2) in enumerate(floor.dims, start=1)
        if value > 0
    ]
    stairs = _stairs(fid, floor, all_floors, index)
    assumed = ["elevation_mm"] if elevation_assumed else []
    return {
        "id": fid,
        "name": name,
        "elevation_mm": elevation,
        "rooms": room_out,
        "walls": plan_walls,
        "openings": openings,
        "dimensions": dims,
        "stairs": stairs,
        "risers": [],
        "rack_candidates": [],
        "assumed_fields": assumed,
    }


def _room_type(room: dict) -> str:
    """Loại phòng. Phòng ngoài trời chỉ được gán khi nằm trong lớp sân (site); còn lại coi là trong nhà."""
    kind = classify_room_name(room["name"])
    if kind in OUTDOOR_TYPES and not room.get("site"):
        return "khac"
    return kind


def _empty_floor() -> dict:
    return {"id": "F1", "name": "Tầng 1", "elevation_mm": 0, "rooms": [], "walls": [],
            "assumed_fields": ["elevation_mm"]}


BRIDGE_GAP_MM = 3600.0  # khe tối đa giữa hai đầu tường thẳng hàng được nối khi phòng không khép được (giả định)
BRIDGE_MIN_DOOR_LINE_MM = 450.0  # nét cửa thẳng ngắn hơn mức này (cạnh khung 10 mm) không dùng để nối khe tường
BRIDGE_CORNER_MM = 800.0  # khe tối đa giữa đầu tường và tường vuông góc (góc hở) được nối
BRIDGE_LINE_TOL_MM = 60.0  # hai tường cùng đường khi tim lệch nhau không quá mức này
WINDOW_WALL_REACH_MM = 600.0  # cửa sổ cách đường tim tường gần nhất tối đa bấy nhiêu mới coi là nằm trên tường đó


def _window_closures(floor: _Floor) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    """Cửa sổ là khe trên tường: đóng lại bằng đoạn dọc đường tim tường gần nhất để vùng khép kín không bị hở."""
    out = []
    for (cx, cy), width in getattr(floor, "windows", []):
        best = None
        for wall in floor.walls:
            if not (wall.p1 and wall.p2):
                continue
            d = _seg_dist((cx, cy), wall.p1, wall.p2)
            if d <= WINDOW_WALL_REACH_MM and (best is None or d < best[0]):
                best = (d, wall)
        if best is None:
            continue
        (x1, y1), (x2, y2) = best[1].p1, best[1].p2
        length = math.hypot(x2 - x1, y2 - y1)
        if length < 1e-6:
            continue
        ux, uy = (x2 - x1) / length, (y2 - y1) / length
        t = (cx - x1) * ux + (cy - y1) * uy  # chiếu tâm cửa sổ lên đường tim tường
        px, py = x1 + t * ux, y1 + t * uy
        h = width / 2 + 50
        out.append(((px - h * ux, py - h * uy), (px + h * ux, py + h * uy)))
    return out


def _closure_segments_for(floor: _Floor):
    return _closure_segments(_Items(door_arcs=floor.door_arcs, door_lines=floor.door_lines))


def _plan_walls(fid: str, walls: list[_Wall], warnings: list[dict]) -> list[dict]:
    out = []
    seq = 0
    for wall in walls:
        if wall.p1 is None or wall.p2 is None:
            continue
        length = math.hypot(wall.p2[0] - wall.p1[0], wall.p2[1] - wall.p1[1])
        if length < 1.0:
            continue
        seq += 1
        thickness = min(600.0, max(50.0, wall.thickness))
        assumed = wall.assumed_thickness
        out.append({
            "id": f"W-{fid}-{seq:03d}",
            "p1": _p(wall.p1),
            "p2": _p(wall.p2),
            "thickness_mm": round(thickness, 1),
            "material": wall.material,
            "confidence": 0.7 if assumed else 0.85,
            "needs_confirmation": assumed or wall.material != "gach",
            "assumed_fields": (["thickness_mm"] if assumed else []) + ["material"],
        })
    if walls and not out:
        warnings.append(_warn("no_walls", "Không dựng được đoạn tường nào.", "warning", fid))
    out = merge_collinear(out)  # nối tường bị đứt bởi khe nhỏ (trụ, đầu vách) thành tường liền
    for seq, wall in enumerate(out, start=1):
        wall["id"] = f"W-{fid}-{seq:03d}"
    return out


def _barrier_lines(floor: _Floor) -> list[tuple]:
    """Nét cửa dùng làm vật cản: bỏ cánh cửa (nét bắt đầu ở tâm cung cửa), giữ nét cửa sổ."""
    centers = [arc[0] for arc in floor.door_arcs]
    center_index = _Buckets(ENDPOINT_TOL_MM)
    for index, c in enumerate(centers):
        center_index.add_box((c[0], c[1], c[0], c[1]), index)
    out = []
    for a, b in floor.door_lines:
        is_leaf = any(
            math.hypot(p[0] - centers[ci][0], p[1] - centers[ci][1]) <= ENDPOINT_TOL_MM
            for p in (a, b) for ci in center_index.near(p[0], p[1], ENDPOINT_TOL_MM)
        )
        if not is_leaf:
            out.append((a, b))
    return out


def _openings(fid, floor, doors, plan_walls, warnings, barriers) -> list[dict]:
    out: list[dict] = []
    candidates: list[tuple[str, tuple[float, float], float, bool]] = []
    for _center, radius, seg in doors:
        if seg is None:
            continue
        mid = ((seg[0][0] + seg[1][0]) / 2, (seg[0][1] + seg[1][1]) / 2)
        candidates.append(("cua_di", mid, radius, False))
    for name, pos in floor.door_blocks:
        kind = "cua_so" if ("window" in _norm(name) or "so" in _norm(name).split()) else "cua_di"
        candidates.append((kind, pos, DOOR_WIDTH_DEFAULT_MM, True))
    wall_index = _wall_index(plan_walls)
    narrow = 0
    for kind, center, width, assumed in candidates:
        if width < MIN_OPENING_MM:
            narrow += 1
            continue
        wall = _nearest_wall(center, plan_walls, wall_index)
        if wall is None:
            warnings.append(_warn("opening_no_wall", "Có cửa không nằm trên tường nào, bỏ qua.",
                                  "info", fid))
            continue
        out.append({
            "id": f"O-{fid}-{len(out) + 1:02d}",
            "kind": kind,
            "wall_id": wall["id"],
            "center_mm": _p(center),
            "width_mm": round(width, 1),
            "role": "phu",
            "confidence": 0.6 if assumed else 0.85,
            "assumed_fields": ["width_mm"] if assumed else [],
        })
    for kind, center, width, _used in _window_groups(barriers):
        if width < MIN_OPENING_MM:
            narrow += 1
            continue
        wall = _nearest_wall(center, plan_walls, wall_index)
        if wall is None:
            continue
        out.append({
            "id": f"O-{fid}-{len(out) + 1:02d}",
            "kind": "cua_so",
            "wall_id": wall["id"],
            "center_mm": _p(center),
            "width_mm": round(width, 1),
            "role": "phu",
            "confidence": 0.8,
            "assumed_fields": [],
        })
    for center, width in getattr(floor, "windows", []):
        if width < MIN_OPENING_MM:
            narrow += 1
            continue
        wall = _nearest_wall(center, plan_walls, wall_index)
        if wall is None:
            warnings.append(_warn("opening_no_wall", "Có cửa không nằm trên tường nào, bỏ qua.", "info", fid))
            continue
        out.append({
            "id": f"O-{fid}-{len(out) + 1:02d}",
            "kind": "cua_so",
            "wall_id": wall["id"],
            "center_mm": _p(center),
            "width_mm": round(width, 1),
            "role": "phu",
            "confidence": 0.75,
            "assumed_fields": [],
        })
    if narrow:
        warnings.append(_warn(
            "opening_too_narrow",
            f"Bỏ {narrow} nét cửa hẹp hơn {MIN_OPENING_MM:g} mm (mảnh khung cửa hoặc nét vụn, không phải cửa).",
            "info", fid,
        ))
    before = len(out)
    out = _dedupe_openings(out)
    for seq, opening in enumerate(out, start=1):
        opening["id"] = f"O-{fid}-{seq:02d}"
    if len(out) < before:
        warnings.append(_warn(
            "opening_merged",
            f"Gộp {before - len(out)} cửa chồng lên nhau (nhiều cung hoặc nét của cùng một cửa).",
            "info", fid,
        ))
    return out


def _dedupe_openings(openings: list[dict]) -> list[dict]:
    """Gộp các cửa cùng loại có tâm gần nhau (một cửa vẽ bằng nhiều cung hoặc block chồng lên nhau): giữ cái rộng nhất.

    Hai cửa gần nhau khi khoảng cách tâm không quá nửa bề rộng của cửa rộng hơn (và ít nhất MIN_OPENING_MM / 2).
    Hai cánh của cửa đôi đặt cách nhau cả bề rộng cánh nên không bị gộp (mỗi cánh một cửa).
    """
    kept: list[dict] = []
    for opening in sorted(openings, key=lambda o: -o["width_mm"]):
        cx, cy = opening["center_mm"]
        duplicate = False
        for other in kept:
            if other["kind"] != opening["kind"]:
                continue
            ox, oy = other["center_mm"]
            if math.hypot(cx - ox, cy - oy) <= max(MIN_OPENING_MM / 2, 0.5 * other["width_mm"]):
                duplicate = True
                break
        if not duplicate:
            kept.append(opening)
    order = {id(o): i for i, o in enumerate(openings)}
    kept.sort(key=lambda o: order[id(o)])
    return kept


def _window_groups(lines):
    """Cửa sổ: ba nét song song cùng chiều dài nằm trong bề dày tường (cách nhau không quá 600 mm)."""
    groups: dict[tuple, list] = {}
    for a, b in lines:
        if abs(a[1] - b[1]) <= 1.0:
            key = ("h", round(min(a[0], b[0])), round(max(a[0], b[0])))
            groups.setdefault(key, []).append(((a[0] + b[0]) / 2, a[1]))
        elif abs(a[0] - b[0]) <= 1.0:
            key = ("v", round(min(a[1], b[1])), round(max(a[1], b[1])))
            groups.setdefault(key, []).append(((a[0]), (a[1] + b[1]) / 2))
    out = []
    for key, members in groups.items():
        if len(members) < 2:
            continue
        perp = [m[1] if key[0] == "h" else m[0] for m in members]
        if max(perp) - min(perp) > WINDOW_SPREAD_MAX_MM:
            continue
        lo, hi = key[1], key[2]
        along = (lo + hi) / 2
        mean_perp = sum(perp) / len(perp)
        center = (along, mean_perp) if key[0] == "h" else (mean_perp, along)
        out.append(("cua_so", center, float(hi - lo), False))
    return out


def _wall_index(plan_walls) -> _Buckets:
    """Lưới không gian cho tường: mỗi tường được gắn vào các ô phủ bbox mở rộng REACH_MM."""
    index = _Buckets(1000.0)
    for pos, w in enumerate(plan_walls):
        p1, p2 = w["p1"], w["p2"]
        index.add_box((min(p1[0], p2[0]) - REACH_MM, min(p1[1], p2[1]) - REACH_MM,
                       max(p1[0], p2[0]) + REACH_MM, max(p1[1], p2[1]) + REACH_MM), pos)
    return index


def _nearest_wall(point, plan_walls, index: _Buckets):
    """Tường gần cửa nhất. Cửa nằm trong khe hở giữa hai đoạn tường vẫn khớp với tường cùng đường."""
    best, best_score = None, math.inf
    for pos in index.near(point[0], point[1], 0.0):
        wall = plan_walls[pos]
        p1, p2 = wall["p1"], wall["p2"]
        tol = wall["thickness_mm"] / 2 + 300
        if abs(p1[1] - p2[1]) <= 1.0:  # tường ngang
            perp = abs(point[1] - p1[1])
            along = point[0]
            lo, hi = sorted((p1[0], p2[0]))
        elif abs(p1[0] - p2[0]) <= 1.0:  # tường đứng
            perp = abs(point[0] - p1[0])
            along = point[1]
            lo, hi = sorted((p1[1], p2[1]))
        else:
            perp = _seg_dist(point, p1, p2)
            along = None
            lo = hi = 0.0
        if perp > tol:
            continue
        outside = 0.0
        if along is not None:
            outside = max(0.0, lo - along, along - hi)
            if outside > 1500:
                continue
        score = perp + outside
        if score < best_score:
            best, best_score = wall, score
    return best


def _stairs(fid, floor, all_floors, index) -> list[dict]:
    out = []
    for seq, poly in enumerate(floor.stair_polys, start=1):
        to_floor = f"F{index + 1}" if index < len(all_floors) else f"F{max(1, index - 1)}"
        out.append({
            "id": f"S-{fid}-{seq:02d}",
            "polygon": [_p(p) for p in poly],
            "direction_deg": 0.0,
            "to_floor_id": to_floor,
            "confidence": 0.6,
            "assumed_fields": ["direction_deg", "to_floor_id"],
        })
    return out


def _p(point) -> list[float]:
    return [round(float(point[0]), 1), round(float(point[1]), 1)]


WALL_LABEL_MATCH_RATIO = 0.5  # ít nhất ngần này nhãn phòng phải nằm trong khung tường AutoCAD (mở rộng 3 m)


def _walls_match_labels(rects, texts) -> bool:
    """Tường AutoCAD có cùng bản vẽ với DXF không: phần lớn nhãn phòng phải nằm gần vùng tường. Không có nhãn thì tin."""
    labels = [t for t in texts if is_room_label(t[0])]
    if not labels:
        return True
    x0 = min(r[0] for r in rects) - DOOR_FLOOR_REACH_MM
    y0 = min(r[1] for r in rects) - DOOR_FLOOR_REACH_MM
    x1 = max(r[2] for r in rects) + DOOR_FLOOR_REACH_MM
    y1 = max(r[3] for r in rects) + DOOR_FLOOR_REACH_MM
    inside = sum(1 for t in labels if x0 <= t[1] <= x1 and y0 <= t[2] <= y1)
    return inside / len(labels) >= WALL_LABEL_MATCH_RATIO


def _warn(code: str, message: str, severity: str, ref: str | None) -> dict:
    return {"code": code, "message": message, "severity": severity, "ref": ref}


# ---------------------------------------------------------------- lưới và loang
class _Grid:
    """Lưới ô vuông. blocked: ô tường/cửa kín. owner: id phòng (-1 nếu chưa).

    Phòng chỉ gồm ô không bị chặn (lòng phòng). Không mở rộng vào tường, nên diện tích là thông thủy.
    """

    def __init__(self, floor: _Floor, budget: _Budget) -> None:
        minx, miny, maxx, maxy = floor.bbox
        # Lưới ô phủ cả vùng lưới trục: ô trục có thể rộng hơn phần có tường.
        if len(floor.axes_x) >= 2 and len(floor.axes_y) >= 2:
            minx, maxx = min(minx, floor.axes_x[0]), max(maxx, floor.axes_x[-1])
            miny, maxy = min(miny, floor.axes_y[0]), max(maxy, floor.axes_y[-1])
        minx -= MARGIN_MM
        miny -= MARGIN_MM
        maxx += MARGIN_MM
        maxy += MARGIN_MM
        cell = CELL_MM
        nx = int(math.ceil((maxx - minx) / cell)) + 1
        ny = int(math.ceil((maxy - miny) / cell)) + 1
        if nx * ny > MAX_CELLS:
            cell = math.sqrt((maxx - minx) * (maxy - miny) / MAX_CELLS) * 1.05
            nx = int(math.ceil((maxx - minx) / cell)) + 1
            ny = int(math.ceil((maxy - miny) / cell)) + 1
        self.minx, self.miny, self.cell = minx, miny, cell
        self.nx, self.ny = nx, ny
        n = nx * ny
        self.blocked = bytearray(n)
        self.owner = array("i", [-1]) * n
        self.floor = floor
        self.budget = budget
        self.room_meta: dict[int, dict] = {}

    # tọa độ <-> ô
    def idx(self, i: int, j: int) -> int:
        return j * self.nx + i

    def cell_of(self, x: float, y: float) -> tuple[int, int]:
        i = int((x - self.minx) // self.cell)
        j = int((y - self.miny) // self.cell)
        return min(max(i, 0), self.nx - 1), min(max(j, 0), self.ny - 1)

    def center(self, i: int, j: int) -> tuple[float, float]:
        return self.minx + (i + 0.5) * self.cell, self.miny + (j + 0.5) * self.cell

    def _neighbors(self, i: int, j: int):
        if i > 0:
            yield i - 1, j
        if i < self.nx - 1:
            yield i + 1, j
        if j > 0:
            yield i, j - 1
        if j < self.ny - 1:
            yield i, j + 1

    # vẽ tường
    def rasterize_walls(self) -> None:
        min_band = MIN_RASTER_WALL_CELLS * self.cell
        for wall in self.floor.walls:
            if wall.p1 and wall.p2 and wall.thickness < min_band:
                # Vách kính 10 mm mỏng hơn ô lưới: chỉ chặn ô có tâm trong hình tường nên sẽ rò. Nâng lên độ dày tối thiểu.
                self._fill_band(wall.p1, wall.p2, min_band)
            elif wall.poly:
                self._fill_poly(wall.poly, wall.thickness)
            elif wall.p1 and wall.p2:
                self._fill_band(wall.p1, wall.p2, wall.thickness)

    def _fill_poly(self, poly, thickness: float) -> None:
        x0, y0, x1, y1 = (min(p[0] for p in poly), min(p[1] for p in poly),
                          max(p[0] for p in poly), max(p[1] for p in poly))
        i0, j0 = self.cell_of(x0, y0)
        i1, j1 = self.cell_of(x1, y1)
        self.budget.grid((i1 - i0 + 1) * (j1 - j0 + 1))
        for j in range(j0, j1 + 1):
            for i in range(i0, i1 + 1):
                cx, cy = self.center(i, j)
                if _point_in_poly(cx, cy, poly):
                    self.blocked[self.idx(i, j)] = 1

    def _fill_band(self, a, b, thickness: float) -> None:
        h = thickness / 2
        i0, j0 = self.cell_of(min(a[0], b[0]) - h, min(a[1], b[1]) - h)
        i1, j1 = self.cell_of(max(a[0], b[0]) + h, max(a[1], b[1]) + h)
        self.budget.grid((i1 - i0 + 1) * (j1 - j0 + 1))
        for j in range(j0, j1 + 1):
            for i in range(i0, i1 + 1):
                cx, cy = self.center(i, j)
                if _seg_dist((cx, cy), a, b) <= h:
                    self.blocked[self.idx(i, j)] = 1

    def block_segments(self, segments) -> None:
        """Nét cửa và đoạn đóng cửa: chặn đường đi, lan ra một ô mỗi phía để không hở."""
        step = self.cell / 4
        for a, b in segments:
            if a is None or b is None:
                continue
            length = math.hypot(b[0] - a[0], b[1] - a[1])
            steps = max(1, int(length / step))
            self.budget.grid(steps * 9)
            for s in range(steps + 1):
                t = s / steps
                i, j = self.cell_of(a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))
                for di in (-1, 0, 1):
                    for dj in (-1, 0, 1):
                        ii, jj = i + di, j + dj
                        if 0 <= ii < self.nx and 0 <= jj < self.ny:
                            self.blocked[self.idx(ii, jj)] = 1

    # loang phòng
    def rooms_for_texts(self, floor: _Floor, fid: str, warnings: list[dict]) -> list[dict]:
        seeds = [t for t in floor.texts if is_room_label(t[0])]
        results: list[dict | None] = [None] * len(seeds)
        pending: list[tuple[int, str, float, float, float]] = []  # nhãn chưa khép được tường
        flooded: list[tuple] = []  # (vị trí nhãn, tên, x, y, ô loang được)
        for pos, (label, x, y, height) in enumerate(seeds):
            name = clean_label(label, 200)
            if not name:
                continue
            site = next((poly for poly in floor.site_polys if _point_in_poly(x, y, poly)), None)
            if site is not None:
                record = self._record(name, _poly_mm(site), 0.9, False, [], None)
                record["site"] = True
                results[pos] = record
                continue
            cells = self._flood(x, y)
            if cells is None:
                pending.append((pos, name, x, y, height))
                continue
            flooded.append((pos, name, x, y, cells))

        # Nhiều nhãn chung một vùng khép kín: phòng có cửa/tường hở nên dính vào hành lang. Bước 1: nhãn một mình
        # trong vùng của nó là phòng. Bước 2: các nhãn dính nhau được loang lại với khe tường thẳng hàng đã nối
        # (cửa phòng đóng lại), nhãn nào tách được thì thành phòng. Bước 3: phần còn dính (hành lang nhiều nhãn)
        # chia bằng đường cắt thẳng giữa các nhãn, không dùng đường xiên.
        merged = self._claim_singles(flooded, results, warnings, fid, bridged=False)
        if merged:
            bridges = self._gap_bridges()
            if bridges:
                saved = bytearray(self.blocked)
                self.block_segments(bridges)
                again = []
                for pos, name, x, y, cells in merged:
                    redo = self._flood(x, y)
                    again.append((pos, name, x, y, redo if redo is not None else cells))
                self.blocked = saved
                merged = self._claim_singles(again, results, warnings, fid, bridged=True)
            self._split_groups(merged, results, warnings, fid)

        # Lối đi không có ký hiệu cửa (cửa kính, vòm): nối khe giữa hai đầu tường thẳng hàng rồi loang lại.
        if pending:
            pending = self._flood_bridged(pending, results, warnings, fid)

        # Tường không khép kín (mặt bằng mở, vách kính): loang trong ô lưới trục chứa nhãn, sau khi các phòng
        # khép kín đã nhận ô của mình. Nhiều nhãn chung một ô trục thì chia ô theo nhãn gần nhất.
        bounds = {pos: self._axis_bounds(x, y) for pos, _name, x, y, _h in pending}
        for pos, name, x, y, height in pending:
            box_ij = bounds[pos]
            cells = None
            if box_ij is not None:
                rivals = [(px, py) for p2, _n, px, py, _h in pending if p2 != pos and bounds[p2] == box_ij]
                cells = self._flood_in_box(x, y, box_ij, rivals)
            if cells and all(self.owner[k] == -1 for k in cells):
                results[pos] = self._claim(cells, name, axis_cell=True)
                warnings.append(_warn("room_axis_cell",
                                      f"Phòng '{name}': không khép được tường quanh nhãn, "
                                      "dựng theo ô lưới trục chứa nhãn. Cần xác nhận.", "warning", fid))
                continue
            half = max(1200.0, 6.0 * (height or 200.0))
            box = [(x - half, y - half), (x + half, y - half), (x + half, y + half), (x - half, y + half)]
            warnings.append(_warn("room_fallback",
                                  f"Phòng '{name}': không khép được tường quanh nhãn, "
                                  "dùng hình chữ nhật quanh nhãn. Cần xác nhận.", "warning", fid))
            results[pos] = self._record(name, box, 0.4, True, ["polygon"], None)
        return [r for r in results if r is not None]

    def _claim_singles(self, flooded, results, warnings, fid, bridged: bool) -> list[tuple]:
        """Nhận các nhãn đứng một mình trong vùng của nó. Trả về các nhãn còn chung vùng với nhãn khác."""
        by_region: dict[tuple[int, int], list[tuple]] = {}
        for item in flooded:
            by_region.setdefault((min(item[4]), len(item[4])), []).append(item)
        rest: list[tuple] = []
        for group in by_region.values():
            cells = group[0][4]
            if any(self.owner[k] != -1 for k in cells):
                if bridged:
                    rest.extend(group)  # vùng đã bị phòng khác nhận: để bước chia xử lý
                    continue
                for _pos, name, _x, _y, _c in group:
                    warnings.append(_warn("room_duplicate", f"Phòng '{name}' trùng vùng với nhãn khác, bỏ qua.",
                                          "info", fid))
                continue
            if len(group) > 1:
                rest.extend(group)
                continue
            pos, name = group[0][0], group[0][1]
            results[pos] = self._claim(cells, name, axis_cell=False)
            if bridged:
                results[pos]["bridged"] = True
                warnings.append(_warn("room_gap_bridged",
                                      f"Phòng '{name}': cửa/tường có khe hở thông ra vùng khác, đã nối khe để tách phòng. "
                                      "Cần xác nhận.", "warning", fid))
        return rest

    def _split_groups(self, rest: list[tuple], results, warnings, fid) -> None:
        """Nhiều nhãn còn chung một vùng: chia bằng đường cắt thẳng (ngang hoặc đứng) ở giữa hai nhãn."""
        by_region: dict[tuple[int, int], list[tuple]] = {}
        for item in rest:
            by_region.setdefault((min(item[4]), len(item[4])), []).append(item)
        for group in by_region.values():
            cells = [k for k in group[0][4] if self.owner[k] == -1]
            if not cells:
                continue
            parts: list[list[int]] = [[] for _ in group]
            for k in cells:
                cx, cy = self.center(k % self.nx, k // self.nx)
                parts[self._side_of(group, cx, cy)].append(k)
            for (pos, name, _x, _y, _c), part in zip(group, parts):
                if not part:
                    continue
                results[pos] = self._claim(part, name, axis_cell=False)
                results[pos]["split"] = True
                warnings.append(_warn("room_split",
                                      f"Phòng '{name}': vùng khép kín có {len(group)} nhãn, chia bằng đường cắt thẳng "
                                      "giữa các nhãn. Cần xác nhận ranh giới.", "info", fid))

    @staticmethod
    def _side_of(group, cx: float, cy: float) -> int:
        """Nhãn sở hữu điểm (cx, cy): mỗi cặp nhãn cắt theo phương hai nhãn cách xa hơn. Không nhãn nào thỏa
        mọi cặp (3 nhãn trở lên) thì lấy nhãn gần nhất."""
        for g, (_p, _n, x, y, _c) in enumerate(group):
            ok = True
            for h, (_p2, _n2, rx, ry, _c2) in enumerate(group):
                if h == g:
                    continue
                if abs(rx - x) >= abs(ry - y):
                    ok = abs(cx - x) <= abs(cx - rx)
                else:
                    ok = abs(cy - y) <= abs(cy - ry)
                if not ok:
                    break
            if ok:
                return g
        return min(range(len(group)), key=lambda g: (group[g][2] - cx) ** 2 + (group[g][3] - cy) ** 2)

    def _gap_bridges(self) -> list[tuple[tuple[float, float], tuple[float, float]]]:
        """Đoạn nối hai đầu tường ngang (hoặc đứng) thẳng hàng cách nhau không quá BRIDGE_GAP_MM."""
        lines: dict[str, list[tuple[float, float, float]]] = {"h": [], "v": []}
        for wall in self.floor.walls:
            if not (wall.p1 and wall.p2):
                continue
            (x1, y1), (x2, y2) = wall.p1, wall.p2
            if abs(y1 - y2) <= 1.0 and abs(x1 - x2) > 1.0:
                lines["h"].append((y1, min(x1, x2), max(x1, x2)))
            elif abs(x1 - x2) <= 1.0 and abs(y1 - y2) > 1.0:
                lines["v"].append((x1, min(y1, y2), max(y1, y2)))
        # Tấm cửa cố định/khung cửa nằm trên đường tường cũng là một phần của hàng tường (cửa đi kính vào showroom).
        for a, b in self.floor.door_lines:
            (x1, y1), (x2, y2) = a, b
            if abs(y1 - y2) <= 1.0 and abs(x1 - x2) >= BRIDGE_MIN_DOOR_LINE_MM:
                lines["h"].append((y1, min(x1, x2), max(x1, x2)))
            elif abs(x1 - x2) <= 1.0 and abs(y1 - y2) >= BRIDGE_MIN_DOOR_LINE_MM:
                lines["v"].append((x1, min(y1, y2), max(y1, y2)))
        corner: list[tuple[tuple[float, float], tuple[float, float]]] = []
        # Góc hở: đầu tường chạm gần (không quá BRIDGE_CORNER_MM) thân một tường vuông góc thì nối vào tường đó.
        for h_coord, x0, x1 in lines["h"]:
            for v_coord, y0, y1 in lines["v"]:
                if not (y0 - BRIDGE_CORNER_MM <= h_coord <= y1 + BRIDGE_CORNER_MM):
                    continue
                if 0 < v_coord - x1 <= BRIDGE_CORNER_MM:
                    corner.append(((x1, h_coord), (v_coord, h_coord)))
                elif 0 < x0 - v_coord <= BRIDGE_CORNER_MM:
                    corner.append(((v_coord, h_coord), (x0, h_coord)))
        for v_coord, y0, y1 in lines["v"]:
            for h_coord, x0, x1 in lines["h"]:
                if not (x0 - BRIDGE_CORNER_MM <= v_coord <= x1 + BRIDGE_CORNER_MM):
                    continue
                if 0 < h_coord - y1 <= BRIDGE_CORNER_MM:
                    corner.append(((v_coord, y1), (v_coord, h_coord)))
                elif 0 < y0 - h_coord <= BRIDGE_CORNER_MM:
                    corner.append(((v_coord, h_coord), (v_coord, y0)))
        out = corner + [(a, b) for a, b in self.floor.door_lines
               if (abs(a[1] - b[1]) <= 1.0 and abs(a[0] - b[0]) >= BRIDGE_MIN_DOOR_LINE_MM)
               or (abs(a[0] - b[0]) <= 1.0 and abs(a[1] - b[1]) >= BRIDGE_MIN_DOOR_LINE_MM)]
        for orient, items in lines.items():
            items.sort()
            groups: list[list[tuple[float, float, float]]] = []
            for it in items:
                if groups and it[0] - groups[-1][-1][0] <= BRIDGE_LINE_TOL_MM:
                    groups[-1].append(it)
                else:
                    groups.append([it])
            for group in groups:
                coord = sum(g[0] for g in group) / len(group)
                spans = sorted((g[1], g[2]) for g in group)
                reach = spans[0][1]
                for start, end in spans[1:]:
                    if 0 < start - reach <= BRIDGE_GAP_MM:
                        a, b = ((reach, coord), (start, coord)) if orient == "h" else ((coord, reach), (coord, start))
                        out.append((a, b))
                    reach = max(reach, end)
        return out

    def _flood_bridged(self, pending, results, warnings, fid):
        """Loang lại các nhãn chưa khép với khe thẳng hàng được nối. Trả danh sách nhãn vẫn chưa khép."""
        bridges = self._gap_bridges()
        if not bridges:
            return pending
        saved = bytearray(self.blocked)
        self.block_segments(bridges)
        still = []
        for item in pending:
            pos, name, x, y, _height = item
            cells = self._flood(x, y)
            if cells is None or any(self.owner[k] != -1 for k in cells):
                still.append(item)
                continue
            results[pos] = self._claim(cells, name, axis_cell=False)
            results[pos]["bridged"] = True
            warnings.append(_warn("room_gap_bridged",
                                  f"Phòng '{name}': tường có khe hở, đã nối khe thẳng hàng (≤ {BRIDGE_GAP_MM / 1000:.1f} m) "
                                  "để khép vùng. Cần xác nhận.", "warning", fid))
        self.blocked = saved  # khe chỉ dùng để tách vùng, không đưa vào bản đồ tường
        return still

    def _claim(self, cells: list[int], name: str, axis_cell: bool) -> dict:
        room_id = len(self.room_meta)
        for k in cells:
            self.owner[k] = room_id
        self.room_meta[room_id] = {"name": name}
        return {"_id": room_id, "name": name, "axis_cell": axis_cell}

    def _axis_bounds(self, x: float, y: float) -> tuple[int, int, int, int] | None:
        """Khung ô lưới (i0, j0, i1, j1) của ô trục chứa điểm. Ngoài trục biên thì lấy mép tường ngoài cùng
        của tầng làm biên. None nếu tầng không có lưới trục (ít nhất 2 trục mỗi phương)."""
        if len(self.floor.axes_x) < 2 or len(self.floor.axes_y) < 2:
            return None
        bx0, by0, bx1, by1 = self.floor.bbox
        xs = sorted(set(self.floor.axes_x) | {bx0, bx1})
        ys = sorted(set(self.floor.axes_y) | {by0, by1})
        lo_x = max((v for v in xs if v <= x), default=None)
        hi_x = min((v for v in xs if v > x), default=None)
        lo_y = max((v for v in ys if v <= y), default=None)
        hi_y = min((v for v in ys if v > y), default=None)
        if None in (lo_x, hi_x, lo_y, hi_y):
            return None
        # Ô lưới có tâm nằm trong khung trục.
        i0 = max(0, math.ceil((lo_x - self.minx) / self.cell - 0.5))
        i1 = min(self.nx - 1, math.floor((hi_x - self.minx) / self.cell - 0.5))
        j0 = max(0, math.ceil((lo_y - self.miny) / self.cell - 0.5))
        j1 = min(self.ny - 1, math.floor((hi_y - self.miny) / self.cell - 0.5))
        if i0 > i1 or j0 > j1:
            return None
        return i0, j0, i1, j1

    def _flood_in_box(self, x: float, y: float, box_ij: tuple[int, int, int, int],
                      rivals: list[tuple[float, float]]) -> list[int] | None:
        """Loang trong khung ô; có nhãn khác cùng ô thì chỉ nhận phần gần nhãn này hơn. Đường chia thẳng
        (ngang hoặc đứng) theo phương hai nhãn cách nhau xa hơn, giống vách ngăn thật."""
        i, j = self.cell_of(x, y)
        # Nhãn nằm đúng trên đường trục: kéo điểm bắt đầu vào trong ô.
        i = min(max(i, box_ij[0]), box_ij[2])
        j = min(max(j, box_ij[1]), box_ij[3])
        keep = None
        if rivals:
            def keep(ii: int, jj: int) -> bool:
                cx, cy = self.center(ii, jj)
                for rx, ry in rivals:
                    if abs(rx - x) >= abs(ry - y):
                        if abs(cx - x) > abs(cx - rx):
                            return False
                    elif abs(cy - y) > abs(cy - ry):
                        return False
                return True
        return self._flood(*self.center(i, j), bounds=box_ij, keep=keep)

    def _flood(self, x: float, y: float, bounds: tuple[int, int, int, int] | None = None,
               keep=None) -> list[int] | None:
        i, j = self.cell_of(x, y)
        start = self.idx(i, j)
        if self.blocked[start]:
            start = self._nearest_free(i, j)
            if start is None:
                return None
        if self.owner[start] != -1:
            return None

        def inside(ii: int, jj: int) -> bool:
            if bounds is not None and not (bounds[0] <= ii <= bounds[2] and bounds[1] <= jj <= bounds[3]):
                return False
            return keep is None or keep(ii, jj)

        if not inside(start % self.nx, start // self.nx):
            return None
        seen = {start}
        queue = deque([start])
        cells: list[int] = []
        max_cells = int(MAX_ROOM_AREA_MM2 / (self.cell * self.cell))
        while queue:
            k = queue.popleft()
            cells.append(k)
            if len(cells) > max_cells:
                self.budget.grid(len(cells))
                return None
            ci, cj = k % self.nx, k // self.nx
            if bounds is None and (ci in (0, self.nx - 1) or cj in (0, self.ny - 1)):
                self.budget.grid(len(cells))
                return None
            for ni, nj in self._neighbors(ci, cj):
                nk = self.idx(ni, nj)
                if nk in seen or self.blocked[nk] or self.owner[nk] != -1 or not inside(ni, nj):
                    continue
                seen.add(nk)
                queue.append(nk)
        self.budget.grid(len(cells))
        return cells

    def _nearest_free(self, i: int, j: int, radius: int = 20) -> int | None:
        for r in range(1, radius + 1):
            for di in range(-r, r + 1):
                for dj in range(-r, r + 1):
                    if max(abs(di), abs(dj)) != r:
                        continue
                    ii, jj = i + di, j + dj
                    if 0 <= ii < self.nx and 0 <= jj < self.ny and not self.blocked[self.idx(ii, jj)]:
                        return self.idx(ii, jj)
        return None

    def finish(self, room: dict) -> dict:
        cells = set()
        target = room["_id"]
        for k in range(self.nx * self.ny):
            if self.owner[k] == target:
                cells.add((k % self.nx, k // self.nx))
        loops = _trace(cells)
        outer = max(loops, key=_signed_area) if loops else []
        poly = [self._to_mm(p) for p in _simplify(outer)]
        if len(loops) == 1:
            snapped = _snap_to_walls(poly, self.floor.walls)
            if snapped is not None:
                poly = snapped
            area_m2 = None  # tính từ đa giác (khớp đúng hình đã đưa về mép trong tường)
        else:
            # Phòng có lỗ (cột, khoảng trống trong phòng): diện tích tính theo ô, không co cạnh.
            area_m2 = sum(_signed_area(loop) for loop in loops) * self.cell * self.cell / 1e6
        if room.get("axis_cell"):  # dựng theo ô lưới trục: gần đúng, cần người dùng xác nhận
            return self._record(room["name"], poly, 0.6, True, ["polygon"], area_m2)
        if room.get("split"):  # vùng chung nhiều nhãn: ranh giới chia theo nhãn gần nhất
            return self._record(room["name"], poly, 0.75, True, [], area_m2)
        if room.get("bridged"):  # tường có khe được nối: vùng khép nhờ giả định, cần xác nhận
            return self._record(room["name"], poly, 0.7, True, [], area_m2)
        return self._record(room["name"], poly, 0.85, False, [], area_m2)

    def _to_mm(self, p) -> tuple[float, float]:
        return self.minx + p[0] * self.cell, self.miny + p[1] * self.cell

    def _record(self, name, polygon, confidence, needs, assumed, area_m2) -> dict:
        poly = [(float(x), float(y)) for x, y in polygon]
        if area_m2 is None:
            area_m2 = _shoelace(poly) / 1e6
        return {
            "name": name,
            "polygon": [[round(x, 1), round(y, 1)] for x, y in poly],
            "area_m2": area_m2,
            "confidence": confidence,
            "needs_confirmation": needs,
            "assumed_fields": assumed,
        }


def _snap_to_walls(poly: list[tuple[float, float]], walls: list[_Wall]) -> list[tuple[float, float]] | None:
    """Đưa cạnh vuông góc của phòng về MÉP TRONG của tường đỡ (lòng thông thủy).

    Mỗi cạnh ngang/đứng tìm tường song song chồng lên nó và gần nhất (trong t/2 + 2 ô). Mặt phòng nằm về
    phía trong phòng (theo trọng tâm), nên mép trong là wc + t/2 (phòng ở trên) hoặc wc - t/2 (phòng ở dưới).
    Đa giác có cạnh xiên, hoặc không có cạnh nào tìm được tường, thì giữ nguyên (trả None).
    """
    n = len(poly)
    if n < 4:
        return None
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        horizontal = abs(a[1] - b[1]) <= 1e-6
        vertical = abs(a[0] - b[0]) <= 1e-6
        if horizontal == vertical:  # cạnh xiên (hoặc cạnh suy biến): không áp dụng
            return None
    cx = sum(p[0] for p in poly) / n
    cy = sum(p[1] for p in poly) / n
    new_x = [p[0] for p in poly]
    new_y = [p[1] for p in poly]
    snapped = 0
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        if abs(a[1] - b[1]) <= 1e-6:  # cạnh ngang: đặt lại y
            wall = _best_parallel_wall(walls, horizontal=True, coord=a[1],
                                       lo=min(a[0], b[0]), hi=max(a[0], b[0]))
            if wall is None:
                continue
            wc = wall.p1[1]
            half = wall.thickness / 2
            value = wc + half if cy > a[1] else wc - half
            new_y[i] = new_y[(i + 1) % n] = value
            snapped += 1
        else:  # cạnh đứng: đặt lại x
            wall = _best_parallel_wall(walls, horizontal=False, coord=a[0],
                                       lo=min(a[1], b[1]), hi=max(a[1], b[1]))
            if wall is None:
                continue
            wc = wall.p1[0]
            half = wall.thickness / 2
            value = wc + half if cx > a[0] else wc - half
            new_x[i] = new_x[(i + 1) % n] = value
            snapped += 1
    if not snapped:
        return None
    out = list(zip(new_x, new_y))
    if _shoelace(out) <= 0:
        return None
    return out


def _best_parallel_wall(walls: list[_Wall], horizontal: bool, coord: float, lo: float, hi: float):
    best, best_d = None, math.inf
    for w in walls:
        if w.p1 is None or w.p2 is None:
            continue
        if horizontal:
            if abs(w.p1[1] - w.p2[1]) > 1.0:
                continue
            wc = w.p1[1]
            wlo, whi = sorted((w.p1[0], w.p2[0]))
        else:
            if abs(w.p1[0] - w.p2[0]) > 1.0:
                continue
            wc = w.p1[0]
            wlo, whi = sorted((w.p1[1], w.p2[1]))
        if min(hi, whi) - max(lo, wlo) <= 1.0:  # phải chồng lên cạnh
            continue
        d = abs(wc - coord)
        if d > w.thickness / 2 + 2 * CELL_MM:
            continue
        if d < best_d:
            best, best_d = w, d
    return best


def _poly_mm(poly) -> list[tuple[float, float]]:
    return [(float(x), float(y)) for x, y in poly]


def _shoelace(poly) -> float:
    s = 0.0
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        s += x1 * y2 - x2 * y1
    return abs(s) / 2.0


def _signed_area(loop) -> float:
    s = 0.0
    n = len(loop)
    for i in range(n):
        x1, y1 = loop[i]
        x2, y2 = loop[(i + 1) % n]
        s += x1 * y2 - x2 * y1
    return s / 2.0


def _trace(cells: set[tuple[int, int]]) -> list[list[tuple[int, int]]]:
    """Biên của tập ô, thành các vòng đỉnh (ngược chiều kim đồng hồ là vòng ngoài)."""
    out: dict[tuple[int, int], list[tuple[int, int]]] = {}

    def edge(a, b):
        out.setdefault(a, []).append(b)

    for i, j in cells:
        if (i, j - 1) not in cells:
            edge((i, j), (i + 1, j))
        if (i + 1, j) not in cells:
            edge((i + 1, j), (i + 1, j + 1))
        if (i, j + 1) not in cells:
            edge((i + 1, j + 1), (i, j + 1))
        if (i - 1, j) not in cells:
            edge((i, j + 1), (i, j))

    loops = []
    while out:
        start = next(iter(out))
        loop = [start]
        cur = start
        while True:
            nexts = out.get(cur)
            if not nexts:
                break
            nxt = nexts.pop()
            if not nexts:
                del out[cur]
            if nxt == start:
                break
            loop.append(nxt)
            cur = nxt
        if len(loop) >= 3:
            loops.append(loop)
    return loops


def _simplify(loop):
    """Bỏ đỉnh thẳng hàng để đa giác gọn (giữ nguyên hình)."""
    if len(loop) < 4:
        return loop
    kept = []
    n = len(loop)
    for i in range(n):
        px, py = loop[i - 1]
        x, y = loop[i]
        nx_, ny_ = loop[(i + 1) % n]
        cross = (x - px) * (ny_ - y) - (y - py) * (nx_ - x)
        if cross != 0:
            kept.append((x, y))
    return kept or loop
