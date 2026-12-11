"""Kiểm tra thiết bị (validate_devices) và đề xuất phương án (build_proposal).

Lỗi (errors) là ràng buộc cứng: camera trong phòng cấm, trên tường, ngoài mặt bằng, tầng không có,
mã trùng, dữ liệu sai. Cảnh báo (warnings): trùng vị trí, thiếu rack, sát tường, phòng không tồn tại.
"""

from __future__ import annotations

import math

from app.design import cameras, rack, wifi
from app.design.context import (
    CAMERA_TYPES,
    DEVICE_TYPES,
    FORBIDDEN_TYPES,
    WALL_CLEARANCE_MM,
    floor_by_id,
    floors_of,
    form_context,
    room_label,
)
from app.validation import RULES

MIN_SPACING_MM = float(RULES["camera"]["placement"]["min_device_spacing_mm"]["value"])
TIA_MAX_MM = float(RULES["tia"]["max_channel_m"]["value"]) * 1000.0
REQUIRED_KEYS = ("id", "type", "floor_id", "x", "y")
PEOPLE_RATE = float(RULES["wifi"]["assumed_people_per_100m2"]["value"])


class NoPlanError(ValueError):
    """Dự án chưa có mặt bằng nào có phòng, không thể đề xuất."""


_PREFIX = {"camera_dome": "CAM-D", "camera_body": "CAM-B", "ap": "AP-"}


def _warn(code: str, message: str, ref: str | None, severity: str = "warning") -> dict:
    return {"code": code, "message": message, "severity": severity, "ref": ref}


def _err(code: str, message: str, device_id: str | None) -> dict:
    return {"code": code, "message": message, "device_id": device_id}


def _shape_error(dev) -> str | None:
    if not isinstance(dev, dict):
        return "Thiết bị phải là một đối tượng."
    for key in REQUIRED_KEYS:
        if key not in dev:
            return f"Thiết bị thiếu trường '{key}'."
    if dev["type"] not in DEVICE_TYPES:
        return "Loại thiết bị không hợp lệ."
    for key in ("x", "y"):
        value = dev[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            return f"Toạ độ '{key}' không phải số hợp lệ."
    return None


def validate_devices(plan: dict, devices: list[dict]) -> dict:
    """Kiểm tra danh sách thiết bị trên mặt bằng. Không sửa dữ liệu, không ghi gì."""
    errors: list[dict] = []
    warnings: list[dict] = []
    floors = floors_of(plan)
    seen_ids: set[str] = set()
    valid: list[dict] = []

    for dev in devices:
        problem = _shape_error(dev)
        dev_id = dev.get("id") if isinstance(dev, dict) and isinstance(dev.get("id"), str) else None
        if problem:
            errors.append(_err("du_lieu_sai", problem, dev_id))
            continue
        if dev["id"] in seen_ids:
            errors.append(_err("trung_ma", f"Mã thiết bị '{dev['id']}' bị trùng.", dev["id"]))
            continue
        seen_ids.add(dev["id"])
        valid.append(dev)

    for dev in valid:
        _check_device(dev, floors, errors, warnings)

    _check_spacing(valid, warnings)
    if valid and not any(d["type"] == "rack" for d in valid):
        warnings.append(_warn("thieu_rack", "Chưa có rack. Cáp chưa có điểm kết thúc.", None))
    return {"errors": errors, "warnings": warnings}


def _check_device(dev: dict, floors, errors: list[dict], warnings: list[dict]) -> None:
    dev_id = dev["id"]
    floor = floor_by_id(floors, dev["floor_id"])
    if floor is None:
        errors.append(_err("tang_khong_co", f"Thiết bị '{dev_id}' ở tầng không có trong mặt bằng.", dev_id))
        return
    p = (float(dev["x"]), float(dev["y"]))
    room_id = dev.get("room_id")
    named = floor.room(room_id)
    if room_id is not None and named is None:
        warnings.append(_warn("phong_khong_ton_tai",
                              f"Thiết bị '{dev_id}' ghi phòng không có trên tầng này.", dev_id))

    if dev["type"] in CAMERA_TYPES:
        # Ràng buộc cứng: theo room_id được ghi VÀ theo hình học (điểm rơi). Chỉ cần một bên trúng là chặn.
        hit = floor.forbidden_at(p)
        if hit is None and named is not None and named["type"] in FORBIDDEN_TYPES:
            hit = named
        if hit is not None:
            errors.append(_err(
                "phong_cam_cam",
                f"Camera '{dev_id}' nằm trong {room_label(hit['type'])}. Không đặt camera ở phòng ngủ, "
                "WC hoặc phòng thay đồ.",
                dev_id,
            ))

    if floor.room_at(p) is None:
        errors.append(_err("ngoai_mat_bang", f"Thiết bị '{dev_id}' nằm ngoài mặt bằng.", dev_id))

    gap = floor.wall_gap(p)
    if gap < 0:
        errors.append(_err("tren_tuong", f"Thiết bị '{dev_id}' nằm trên hoặc trong tường.", dev_id))
    elif gap < WALL_CLEARANCE_MM:
        warnings.append(_warn("sat_tuong",
                              f"Thiết bị '{dev_id}' sát tường, nên lùi ra khoảng cách tối thiểu.", dev_id))


def _check_spacing(devices: list[dict], warnings: list[dict]) -> None:
    for i, a in enumerate(devices):
        for b in devices[i + 1:]:
            if a["floor_id"] != b["floor_id"]:
                continue
            if math.hypot(float(a["x"]) - float(b["x"]), float(a["y"]) - float(b["y"])) < MIN_SPACING_MM:
                warnings.append(_warn("trung_vi_tri",
                                      f"Thiết bị '{a['id']}' và '{b['id']}' gần trùng vị trí.", b["id"]))


def tia_warnings(devices: list[dict], rack_dev: dict | None, floors) -> list[dict]:
    """Cảnh báo tuyến cáp từ rack tới thiết bị vượt TIA-568 (90 m). devices có khóa id, type, floor_id, x, y."""
    if rack_dev is None:
        return []
    out = []
    origin = (rack_dev["floor_id"], (float(rack_dev["x"]), float(rack_dev["y"])))
    for dev in devices:
        if dev is rack_dev or dev.get("type") == "rack":
            continue
        length = rack.route_length_mm(origin[0], origin[1], dev["floor_id"],
                                      (float(dev["x"]), float(dev["y"])), floors)
        if length > TIA_MAX_MM:
            out.append(_warn("vuot_90m",
                             f"Tuyến đến '{dev['id']}' ước tính {length / 1000.0:.0f} m, vượt 90 m (TIA-568).",
                             dev["id"]))
    return out


def _assumptions(fc, floors, users_total: float, rack_auto: bool) -> list[str]:
    notes = [
        "Mọi vị trí là đề xuất tự động, chưa được người dùng xác nhận (assumed = true).",
        "Hướng quan sát: 0 độ là Bắc (trục +y), tăng theo chiều kim đồng hồ.",
        "Camera dome: góc nhìn 100°, nhận diện 6 m (giá trị nhỏ nhất của dải 6 đến 8 m). "
        "Camera thân: góc nhìn 90°, tầm quan sát 30 m.",
        "Suy hao qua tường (dB) và số mũ suy hao là giả định, xem rules.json. Cần đo thực tế khi triển khai.",
    ]
    if fc.security_assumed:
        notes.append(f"Mức an ninh: {LEVEL_NAME[fc.security_level]} (giả định, biểu mẫu chưa có).")
    else:
        notes.append(f"Mức an ninh: {LEVEL_NAME[fc.security_level]} (do người dùng chọn).")
    notes.append("Số camera theo mật độ mức an ninh là giả định, xem camera.density_by_security_level.")
    if fc.wifi_users_assumed:
        notes.append(f"Số người dùng wifi chưa nhập: giả định {users_total:.0f} người theo diện tích "
                     f"({PEOPLE_RATE:g} người mỗi 100 m²).")
    else:
        notes.append(f"Số người dùng wifi: {users_total:.0f} người (do người dùng nhập).")
    if rack_auto:
        notes.append("Vị trí rack do hệ thống chọn theo tổng chiều dài dây; xác nhận trước khi thi công.")
    return notes


LEVEL_NAME = {"thap": "thấp", "trung_binh": "trung bình", "cao": "cao"}


def build_proposal(plan: dict, form_inputs: dict | None) -> dict:
    """Phương án thiết bị: camera, AP và rack. Thuần quy tắc, không gọi AI, tất định."""
    floors = floors_of(plan)
    if not any(fl.rooms for fl in floors):
        raise NoPlanError("Chưa có mặt bằng để đề xuất. Hãy nhập hoặc phân tích bản vẽ trước.")
    fc = form_context(form_inputs)

    cams, cam_warnings = cameras.plan_cameras(floors, fc)
    if fc.wifi_users is None:
        users_total = float(wifi.estimate_users(floors))
    else:
        users_total = float(fc.wifi_users)
    aps, ap_warnings = wifi.plan_wifi(floors, users_total)

    placed = cams + aps
    rack_info = rack.plan_rack(floors, placed, fc)
    if rack_info is None:
        raise NoPlanError("Không tìm được vị trí đặt rack trên mặt bằng.")

    devices: list[dict] = []
    counters: dict[str, int] = {}
    for raw in placed:
        counters[raw["type"]] = counters.get(raw["type"], 0) + 1
        code = f"{_PREFIX[raw['type']]}{counters[raw['type']]:02d}"
        devices.append(_device(code, raw))
    rack_code = "RACK-01"
    rack_dev = {
        "id": rack_code, "code": rack_code, "type": "rack", "floor_id": rack_info["floor_id"],
        "room_id": rack_info["room_id"], "room_name": rack_info["room_name"],
        "x": rack_info["x"], "y": rack_info["y"], "direction_deg": 0.0, "reason": rack_info["reason"],
        "locked": False, "assumed": True,
    }
    devices.append(rack_dev)

    warnings = list(cam_warnings) + list(ap_warnings)
    warnings.extend(tia_warnings(devices, rack_dev, floors))
    counts = {t: sum(1 for d in devices if d["type"] == t) for t in ("camera_dome", "camera_body", "ap", "rack")}
    return {
        "devices": devices,
        "rack": {"device_id": rack_code, "floor_id": rack_info["floor_id"], "reason": rack_info["reason"]},
        "summary": {
            "cameras": counts["camera_dome"] + counts["camera_body"],
            "aps": counts["ap"],
            "by_type": counts,
        },
        "warnings": warnings,
        "assumptions": _assumptions(fc, floors, users_total, rack_auto=not fc.rack_location),
    }


def build_proposal_from_drawing(plan: dict, layout: dict | None) -> dict:
    """Phương án lấy đúng thiết bị và rack đã vẽ trong bản vẽ (analysis.elv_layout), không tự đề xuất vị trí.

    Bản vẽ không có rack thì chỉ rack được đề xuất. Ổ mạng chưa có loại thiết bị tương ứng nên được báo, không tính cáp.
    """
    floors = floors_of(plan)
    if not any(fl.rooms for fl in floors):
        raise NoPlanError("Chưa có mặt bằng để đề xuất. Hãy nhập hoặc phân tích bản vẽ trước.")
    layout = layout or {}
    devices = [dict(d) for d in layout.get("devices") or []]
    rack_dev = dict(layout["rack"]) if layout.get("rack") else None
    if not devices and rack_dev is None:
        raise NoPlanError("Bản vẽ không có thiết bị ELV nào (camera, AP, rack). Hãy phân tích lại file DXF có thiết bị.")
    warnings: list[dict] = []
    if rack_dev is None:
        info = rack.plan_rack(floors, devices, form_context(None))
        if info is None:
            raise NoPlanError("Bản vẽ chưa có tủ rack và không tìm được vị trí đặt rack.")
        rack_dev = {
            "id": "RACK-01", "code": "RACK-01", "type": "rack", "floor_id": info["floor_id"],
            "room_id": info["room_id"], "room_name": info["room_name"], "x": info["x"], "y": info["y"],
            "direction_deg": 0.0, "reason": info["reason"], "locked": False, "assumed": True,
        }
        warnings.append(_warn("rack_de_xuat", "Bản vẽ chưa có tủ rack, vị trí rack là đề xuất tự động.",
                              rack_dev["id"], "info"))
    devices.append(rack_dev)
    check = validate_devices(plan, devices)
    for err in check["errors"]:
        warnings.append({**err, "severity": "error"})
    warnings.extend(check["warnings"])
    warnings.extend(tia_warnings(devices, rack_dev, floors))
    outlets = len(layout.get("data_outlets") or [])
    if outlets:
        warnings.append(_warn("o_mang_chua_tinh", f"Bản vẽ có {outlets} ổ mạng. Hệ thống chưa có loại thiết bị ổ mạng "
                              "nên chưa tính cáp cho chúng.", None, "info"))
    counts = {t: sum(1 for d in devices if d["type"] == t) for t in ("camera_dome", "camera_body", "ap", "rack")}
    return {
        "devices": devices,
        "rack": {"device_id": rack_dev["id"], "floor_id": rack_dev["floor_id"], "reason": rack_dev["reason"]},
        "summary": {"cameras": counts["camera_dome"] + counts["camera_body"], "aps": counts["ap"], "by_type": counts},
        "warnings": warnings,
        "assumptions": ["Thiết bị và rack lấy đúng vị trí trong bản vẽ (assumed = false), không tự đề xuất."],
        "source": "drawing",
    }


def _device(code: str, raw: dict) -> dict:
    out = {
        "id": code, "code": code, "type": raw["type"], "floor_id": raw["floor_id"],
        "room_id": raw["room_id"], "room_name": raw["room_name"],
        "x": raw["x"], "y": raw["y"], "direction_deg": raw["direction_deg"],
        "reason": raw["reason"], "locked": False, "assumed": True,
    }
    if "fov" in raw:
        out["fov"] = raw["fov"]
    if "coverage" in raw:
        out["coverage"] = raw["coverage"]
    return out
