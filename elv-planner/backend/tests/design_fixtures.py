"""Dữ liệu dựng sẵn cho kiểm thử bố trí thiết bị: mặt bằng tổng hợp và thiết bị mẫu."""

from __future__ import annotations

import copy

from tests.helpers import FORM_INPUTS, load_sample_plan

__all__ = ["load_sample_plan", "form", "rect_room", "rect_walls", "plan_of", "device"]


def form(**overrides) -> dict:
    """Biểu mẫu đầy đủ như ở tests.helpers.FORM_INPUTS, có thể ghi đè từng trường (dạng giá trị thường)."""
    data = copy.deepcopy(FORM_INPUTS)
    for key, value in overrides.items():
        data[key] = {"value": value, "assumed": False}
    return data


def rect_room(room_id: str, name: str, room_type: str, x0, y0, x1, y1) -> dict:
    poly = [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]
    area = (x1 - x0) * (y1 - y0) / 1e6
    return {
        "id": room_id, "name": name, "type": room_type, "polygon": poly, "area_m2": area,
        "confidence": 0.9, "needs_confirmation": False,
    }


def rect_walls(prefix: str, x0, y0, x1, y1, thickness=200, material="gach") -> list[dict]:
    corners = [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]
    walls = []
    for i in range(4):
        walls.append({
            "id": f"{prefix}-{i + 1}", "p1": corners[i], "p2": corners[(i + 1) % 4],
            "thickness_mm": thickness, "material": material, "confidence": 0.9,
            "needs_confirmation": False,
        })
    return walls


def plan_of(floors: list[dict], plan_id: str = "PT-TEST") -> dict:
    return {
        "schema_version": "1.0",
        "project": {
            "id": plan_id, "name": "Mặt bằng thử", "unit": "mm", "ceiling_height_mm": 3000,
            "north_deg": 0, "assumed_fields": ["ceiling_height_mm", "north_deg"],
        },
        "floors": floors,
    }


def floor(fid: str, name: str, elevation: float, rooms: list, walls: list, openings=None, **extra) -> dict:
    data = {"id": fid, "name": name, "elevation_mm": elevation, "rooms": rooms, "walls": walls}
    if openings is not None:
        data["openings"] = openings
    data.update(extra)
    return data


def device(dev_id: str, dev_type: str, floor_id: str, x: float, y: float, room_id=None, **extra) -> dict:
    data = {
        "id": dev_id, "code": dev_id, "type": dev_type, "floor_id": floor_id, "room_id": room_id,
        "x": x, "y": y, "direction_deg": 0, "reason": "thử", "locked": False, "assumed": True,
    }
    data.update(extra)
    return data
