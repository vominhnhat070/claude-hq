"""Mô hình dữ liệu dùng chung cho ba định dạng xuất.

Nguồn: plan và design của phiên bản hiện tại, kèm kết quả app.cabling.service.compute_cabling (gọi lại mỗi lần xuất,
dùng sửa tay đã lưu trong design.cable_runs). Không ghi gì vào dự án. Đơn vị nội bộ: mm.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date
from functools import cached_property

from app.cabling import service as cabling_service
from app.services.projects import drawn_trays

# Khoảng cách giữa các tầng khi dựng mặt bằng nối tiếp trên bản vẽ DXF và PDF (mm).
FLOOR_GAP_MM = 3000.0
MISSING_PLAN = "Chưa có mặt bằng để xuất. Hãy nhập hoặc phân tích bản vẽ trước."
MISSING_DEVICES = "Chưa có thiết bị để xuất. Hãy đề xuất và lưu thiết bị trước."


class ExportUnavailable(Exception):
    """Dữ liệu chưa đủ để xuất. Thông báo tiếng Việt, API trả 409."""


@dataclass
class ExportModel:
    project_id: int
    project_name: str
    address: str | None
    author: str
    issued_on: date
    plan: dict
    design: dict
    result: dict
    devices: list[dict] = field(default_factory=list)
    trays: list[dict] | None = None

    @cached_property
    def straight_runs(self) -> list[dict]:
        """Tuyến không tách làn, để vẽ DXF thẳng. Chiều dài và vật tư vẫn lấy từ result."""
        result = cabling_service.compute_cabling(self.plan, self.design, None, trays=self.trays, lanes=False)
        return [r for r in result["runs"] if r.get("polyline")]

    @property
    def floors(self) -> list[dict]:
        return self.plan["floors"]

    @property
    def runs(self) -> list[dict]:
        return self.result["runs"]

    @property
    def reachable_runs(self) -> list[dict]:
        return [r for r in self.runs if r.get("polyline")]

    @property
    def racks(self) -> list[dict]:
        return [d for d in self.devices if d["type"] == "rack"]

    def devices_of(self, kind: str) -> list[dict]:
        return [d for d in self.devices if d["type"] == kind]

    @property
    def cameras(self) -> list[dict]:
        return self.devices_of("camera_dome") + self.devices_of("camera_body")

    @property
    def aps(self) -> list[dict]:
        return self.devices_of("ap")

    def floor_name(self, floor_id: str) -> str:
        for fl in self.floors:
            if fl["id"] == floor_id:
                return fl["name"]
        return floor_id

    def bom_item(self, code: str) -> dict | None:
        for item in self.result["bom"]["items"]:
            if item["code"] == code:
                return item
        return None


def check_available(plan: Mapping | None, design: Mapping | None) -> str | None:
    """Lý do khóa xuất (tiếng Việt), hoặc None khi có thể xuất. Không tính cáp."""
    if not plan or not any(fl.get("rooms") for fl in plan.get("floors") or []):
        return MISSING_PLAN
    if not design or not (design.get("devices") or []):
        return MISSING_DEVICES
    if not any(d.get("type") == "rack" for d in design["devices"]):
        return "Chưa có rack. Cáp cần điểm kết thúc ở rack."
    return None


def floor_offsets(plan: Mapping) -> dict[str, tuple[float, float]]:
    """Dịch từng tầng để các tầng nằm cạnh nhau: góc trái dưới của mỗi tầng về gốc, rồi xếp ngang."""
    boxes: dict[str, tuple[float, float, float, float]] = {}
    for fl in plan["floors"]:
        xs, ys = [], []
        for room in fl.get("rooms", []):
            xs += [p[0] for p in room["polygon"]]
            ys += [p[1] for p in room["polygon"]]
        for wall in fl.get("walls", []):
            xs += [wall["p1"][0], wall["p2"][0]]
            ys += [wall["p1"][1], wall["p2"][1]]
        if not xs:
            xs, ys = [0.0], [0.0]
        boxes[fl["id"]] = (min(xs), min(ys), max(xs), max(ys))
    width = max((b[2] - b[0] for b in boxes.values()), default=0.0)
    step = width + FLOOR_GAP_MM
    out: dict[str, tuple[float, float]] = {}
    for index, fl in enumerate(plan["floors"]):
        x0, y0, _, _ = boxes[fl["id"]]
        out[fl["id"]] = (index * step - x0, -y0)
    return out


def load_model(project, author_name: str, today: date | None = None) -> ExportModel:
    """Dựng mô hình xuất từ phiên bản hiện tại của dự án. Thiếu dữ liệu thì ExportUnavailable."""
    current = project.current_version
    plan = current.plan_json if current is not None else None
    design = current.design_json if current is not None else None
    reason = check_available(plan, design)
    if reason is not None:
        raise ExportUnavailable(reason)
    trays = drawn_trays(project)
    try:
        result = cabling_service.compute_cabling(plan, design, project.form_inputs_json, trays=trays)
    except cabling_service.CablingError as exc:
        raise ExportUnavailable(str(exc)) from None
    return ExportModel(
        project_id=project.id,
        project_name=project.name,
        address=(plan.get("project") or {}).get("address"),
        author=author_name,
        issued_on=today or date.today(),
        plan=plan,
        design=design,
        result=result,
        devices=list(design.get("devices") or []),
        trays=trays,
    )
