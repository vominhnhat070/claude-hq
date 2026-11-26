"""Ngữ cảnh dùng chung cho bố trí và kiểm tra: tầng, phòng, tường, biểu mẫu, ràng buộc phòng cấm.

Mọi ngưỡng đọc từ app/config/rules.json (RULES). Không có số cứng ở đây ngoài kiểu dữ liệu.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.analysis.room_types import OUTDOOR_TYPES
from app.design import geometry as g
from app.validation import RULES

CAMERA_TYPES = ("camera_dome", "camera_body")
DEVICE_TYPES = ("camera_dome", "camera_body", "ap", "rack")
FORBIDDEN_TYPES = frozenset(RULES["camera"]["forbidden_room_types"]["value"])
ROOM_LABELS: dict[str, str] = RULES["room_types"]["value"]
WALL_CLEARANCE_MM = float(RULES["camera"]["placement"]["wall_clearance_mm"]["value"])


def room_label(room_type: str) -> str:
    return ROOM_LABELS.get(room_type, room_type)


@dataclass
class Floor:
    """Một tầng của mặt bằng, đã gom sẵn phòng và tường để tra cứu."""

    id: str
    name: str
    elevation_mm: float
    rooms: list[dict]
    walls: list[dict]
    openings: list[dict] = field(default_factory=list)
    risers: list[dict] = field(default_factory=list)
    rack_candidates: list[dict] = field(default_factory=list)

    def room(self, room_id: str | None) -> dict | None:
        if room_id is None:
            return None
        for r in self.rooms:
            if r["id"] == room_id:
                return r
        return None

    def indoor_rooms(self) -> list[dict]:
        return [r for r in self.rooms if r["type"] not in OUTDOOR_TYPES]

    def room_at(self, p) -> dict | None:
        """Phòng đầu tiên chứa điểm p (biên tính là trong)."""
        for r in self.rooms:
            if g.point_in_polygon(p, r["polygon"], boundary=True):
                return r
        return None

    def forbidden_at(self, p) -> dict | None:
        """Phòng cấm chứa điểm p theo hình học (biên tính là trong), hoặc None."""
        for r in self.rooms:
            if r["type"] in FORBIDDEN_TYPES and g.point_in_polygon(p, r["polygon"], boundary=True):
                return r
        return None

    def wall_gap(self, p) -> float:
        """Khoảng trống đến mép tường gần nhất (âm nếu nằm trong bề dày tường)."""
        return g.wall_clearance(p, self.walls)


def floors_of(plan: dict) -> list[Floor]:
    """Các tầng theo đúng thứ tự trong plan. Thứ tự này ổn định nên kết quả tất định."""
    result = []
    for fl in plan["floors"]:
        result.append(Floor(
            id=fl["id"],
            name=fl["name"],
            elevation_mm=float(fl["elevation_mm"]),
            rooms=list(fl["rooms"]),
            walls=list(fl["walls"]),
            openings=list(fl.get("openings", [])),
            risers=list(fl.get("risers", [])),
            rack_candidates=list(fl.get("rack_candidates", [])),
        ))
    return result


def floor_by_id(floors: list[Floor], floor_id: str) -> Floor | None:
    for fl in floors:
        if fl.id == floor_id:
            return fl
    return None


@dataclass
class FormCtx:
    """Biểu mẫu đã chuẩn hóa. Trường thiếu được điền mặc định và đánh dấu assumed."""

    security_level: str
    security_assumed: bool
    outdoor_areas: list[dict]
    wifi_users: int | None
    wifi_users_assumed: bool
    rack_location: dict | None
    rack_assumed: bool


def _value(form: dict | None, key: str):
    if not form or form.get(key) is None:
        return None, True
    item = form[key]
    return item.get("value"), bool(item.get("assumed", False))


def form_context(form: dict | None) -> FormCtx:
    level, level_assumed = _value(form, "security_level")
    if level not in ("thap", "trung_binh", "cao"):
        level = RULES["defaults"]["security_level"]["value"]
        level_assumed = True
    areas, _ = _value(form, "outdoor_observe_areas")
    users, users_assumed = _value(form, "wifi_users")
    rack, rack_assumed = _value(form, "rack_location")
    return FormCtx(
        security_level=level,
        security_assumed=level_assumed,
        outdoor_areas=list(areas or []),
        wifi_users=None if users is None else int(users),
        wifi_users_assumed=users_assumed or users is None,
        rack_location=rack,
        rack_assumed=rack_assumed,
    )
