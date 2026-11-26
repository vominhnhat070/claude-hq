"""rules.json: đúng schema, mọi tham số có source và assumed, các khóa mà bộ bố trí cần đều có."""

from __future__ import annotations

import json

from jsonschema import Draft202012Validator

from app.validation import RULES, RULES_PATH, SCHEMA_DIR
from app.analysis.room_types import OUTDOOR_TYPES


def _schema() -> dict:
    return json.loads((SCHEMA_DIR / "rules.schema.json").read_text(encoding="utf-8"))


def _params(node, path=""):
    """Duyệt đệ quy, trả về (đường dẫn, tham số) cho mọi đối tượng có đủ khóa value/unit/source/assumed."""
    if isinstance(node, dict):
        if {"value", "unit", "source", "assumed"} <= set(node):
            yield path, node
            return
        for key, child in node.items():
            if key.startswith("$"):
                continue
            yield from _params(child, f"{path}.{key}" if path else key)


def test_rules_json_khop_rules_schema():
    errors = sorted(Draft202012Validator(_schema()).iter_errors(RULES), key=str)
    assert errors == [], [e.message for e in errors][:3]


def test_moi_tham_so_co_nguon_va_co_co_assumed_dung():
    for path, param in _params(RULES):
        assert param["source"].strip(), path
        assert isinstance(param["assumed"], bool), path
        if param["source"] == "giả định":
            assert param["assumed"] is True, path


def test_co_day_du_khoa_cho_bo_bo_tri_camera():
    placement = RULES["camera"]["placement"]
    for key in ("wall_clearance_mm", "corner_inset_mm", "body_wall_inset_mm", "outdoor_inset_mm",
                "door_outside_offset_mm", "target_zone_mm", "min_device_spacing_mm", "coverage_grid_mm"):
        assert key in placement, key
        assert placement[key]["value"] > 0, key
    roles = RULES["camera"]["room_roles"]
    assert set(roles) == {"asset_room_types", "corridor_room_types", "dome_room_types"}


def test_loai_phong_trong_quy_tac_deu_la_ma_hop_le():
    from app.validation import PLAN_SCHEMA

    allowed = set(PLAN_SCHEMA["$defs"]["roomType"]["enum"])
    groups = [
        RULES["camera"]["room_roles"]["asset_room_types"],
        RULES["camera"]["room_roles"]["corridor_room_types"],
        RULES["camera"]["room_roles"]["dome_room_types"],
        RULES["camera"]["forbidden_room_types"],
        RULES["wifi"]["closed_room_types"],
        RULES["wifi"]["excluded_room_types"],
        RULES["wifi"]["priority_room_types"],
        RULES["wifi"]["corridor_room_types"],
        RULES["rack"]["preferred_room_types"],
        RULES["rack"]["excluded_room_types"],
    ]
    for group in groups:
        assert set(group["value"]) <= allowed, group
    assert set(OUTDOOR_TYPES) <= allowed


def test_nguong_wifi_va_rack_co_mat():
    assert RULES["wifi"]["assumed_people_per_100m2"]["assumed"] is True
    assert RULES["wifi"]["path_loss_exponent"]["value"] > 0
    assert RULES["wifi"]["coverage_grid_mm"]["value"] > 0
    assert RULES["rack"]["floor_tolerance_pct"]["value"] >= 0
    assert RULES["rack"]["grid_step_mm"]["value"] > 0
    assert RULES["defaults"]["security_level"]["value"] in {"thap", "trung_binh", "cao"}
