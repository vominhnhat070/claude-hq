"""Vật tư từ tuyến và thùng cáp: NVR, ổ cứng, PoE, switch, tủ rack, RJ45, dây nhảy, ống PVC, kẹp, hộp nối, ruột gà.

Mọi hệ số lấy từ rules.json. Mỗi dòng có đơn vị, số lượng, công thức dạng chữ và cờ assumed (lấy từ rules).
Không có số cứng ngoài các hằng đổi đơn vị (86400 s, 1e6, 0,9095).
"""

from __future__ import annotations

import math
from collections.abc import Mapping

from app.validation import RULES

_NVR = RULES["nvr"]
_STO = RULES["storage"]
_POE = RULES["poe"]
_MAT = RULES["materials"]
_RACK = RULES["rack"]
_CAB = RULES["cable"]

NVR_SPARE = float(_NVR["spare_pct"]["value"])
NVR_STEPS = [int(v) for v in _NVR["channel_steps"]["value"]]
NVR_UNIT_CH = int(_NVR["multi_unit_channels"]["value"])
BITRATE_MBPS = float(_STO["bitrate_mbps"]["value"])
DISK_SIZES = [float(v) for v in _STO["disk_sizes_tb"]["value"]]
MAX_BAYS = int(_STO["max_bays"]["value"])
TIB_PER_TB = 0.9095  # 1 TB thập phân = 0,9095 TiB
WATTS = {k: float(v) for k, v in _POE["watts_per_device"]["value"].items()}
POE_SPARE = float(_POE["spare_pct"]["value"])
SWITCH_STEPS = [int(v) for v in _MAT["switch_port_steps"]["value"]]
RJ45_PER_RUN = int(_MAT["rj45_per_run"]["value"])
RJ45_SPARE = float(_MAT["rj45_spare_pct"]["value"])
PATCH_PER_RUN = int(_MAT["patch_cords_per_run"]["value"])
PIPE_M = float(_MAT["pvc_conduit_length_m"]["value"])
CLIP_M = float(_MAT["clip_spacing_m"]["value"])
CORRUGATED_PER_CAM = float(_MAT["corrugated_per_outdoor_cam_m"]["value"])
JBOX_EVERY_M = float(_MAT["junction_box_every_m"]["value"])
RACK_U = _MAT["rack_units"]["value"]
CABINETS = [int(v) for v in RULES["rack"]["cabinet_sizes_u"]["value"]]
PATCH_PORTS = int(RACK_U["patch_panel_ports"])
ASSUMED = {
    "NVR": bool(_NVR["multi_unit_channels"]["assumed"]),
    "HDD": bool(_STO["disk_sizes_tb"]["assumed"]),
    "SW": bool(_MAT["switch_port_steps"]["assumed"]),
    "RACK": bool(_RACK["cabinet_sizes_u"]["assumed"]),
    "PATCH": bool(_MAT["patch_cords_per_run"]["assumed"]),
    "PVC": bool(_MAT["junction_box_every_m"]["assumed"]),
    "RUOT": bool(_MAT["corrugated_per_outdoor_cam_m"]["assumed"]),
}


def _up(value: float) -> int:
    """Làm tròn lên, bỏ sai số nhỏ của số thực."""
    return int(math.ceil(round(value, 6)))


def _step_at_least(need: int, steps: list[int]) -> int:
    return min(s for s in steps if s >= need)


def nvr_channels(cameras: int) -> dict:
    """Số kênh NVR: camera x (1 + dự phòng), làm tròn lên bậc 4/8/16/32. Vượt 32 thì nhiều đầu 32 kênh."""
    needed = _up(cameras * (1 + NVR_SPARE / 100.0))
    if cameras == 0:
        return {"cameras": 0, "needed": 0, "units": 0, "channels_per_unit": 0, "total_channels": 0}
    if needed <= max(NVR_STEPS):
        channels = _step_at_least(needed, NVR_STEPS)
        return {"cameras": cameras, "needed": needed, "units": 1, "channels_per_unit": channels,
                "total_channels": channels}
    units = _up(needed / NVR_UNIT_CH)
    return {"cameras": cameras, "needed": needed, "units": units, "channels_per_unit": NVR_UNIT_CH,
            "total_channels": units * NVR_UNIT_CH}


def storage(cameras: int, days: int, bitrate_mbps: float = BITRATE_MBPS) -> dict:
    """Dung lượng ghi hình: camera x Mbps x 86400 s x ngày / 8 / 1e6 (TB thập phân), đổi sang TiB, chọn ổ."""
    tb = cameras * bitrate_mbps * 86400 * days / 8.0 / 1e6
    best = None
    for size in DISK_SIZES:
        count = _up(tb / size) if tb > 0 else 0
        if count > MAX_BAYS:
            continue
        candidate = (count * size, count, -size, size)
        if best is None or candidate < best:
            best = candidate
    if best is None:
        size = max(DISK_SIZES)
        count = _up(tb / size)
    else:
        _, count, _, size = best
    if tb == 0:
        count, size = 0, 0.0
    return {"cameras": cameras, "days": days, "bitrate_mbps": bitrate_mbps,
            "tb": round(tb, 4), "tib": round(tb * TIB_PER_TB, 4),
            "disk_tb": size, "disk_count": count, "bays": MAX_BAYS, "bays_ok": count <= MAX_BAYS}


def poe(counts: Mapping[str, int]) -> dict:
    """Tổng công suất PoE (W) theo loại thiết bị và cộng dự phòng."""
    watts = sum(counts.get(kind, 0) * WATTS[kind] for kind in WATTS)
    return {"watts": float(watts), "watts_with_spare": round(watts * (1 + POE_SPARE / 100.0), 4),
            "spare_pct": POE_SPARE}


def switch_plan(devices: int) -> dict:
    """Số switch và số cổng mỗi switch: (thiết bị + 1 uplink) x (1 + dự phòng), làm tròn lên cỡ 8/16/24/48."""
    needed = _up((devices + 1) * (1 + RJ45_SPARE / 100.0))
    largest = max(SWITCH_STEPS)
    if needed <= largest:
        return {"count": 1, "ports_each": _step_at_least(needed, SWITCH_STEPS), "needed": needed}
    return {"count": _up(needed / largest), "ports_each": largest, "needed": needed}


def rj45_count(runs: int) -> int:
    """Hạt RJ45: tuyến x 2 đầu x (1 + dự phòng), làm tròn lên."""
    return _up(runs * RJ45_PER_RUN * (1 + RJ45_SPARE / 100.0))


def patch_cord_count(runs: int) -> int:
    return runs * PATCH_PER_RUN


def conduit_materials(conduit_m: float, waste_pct: float) -> dict:
    """Ống PVC cây 2,9 m (có hao hụt), kẹp mỗi 0,8 m, hộp nối mỗi 30 m đi ống."""
    pipes = _up(conduit_m * (1 + waste_pct / 100.0) / PIPE_M) if conduit_m > 0 else 0
    clips = _up(conduit_m / CLIP_M) if conduit_m > 0 else 0
    junction = _up(conduit_m / JBOX_EVERY_M) if conduit_m > 0 else 0
    return {"conduit_m": conduit_m, "pipes": pipes, "clips": clips, "junction_boxes": junction}


def rack_size(nvr_units: int, switches: int, runs: int) -> dict:
    """U cần cho tủ: NVR, switch, patch panel (mỗi 24 cổng), nguồn, dự phòng. Trả cỡ tủ nhỏ nhất đủ, hoặc None."""
    panels = _up(runs / PATCH_PORTS) if runs > 0 else 0
    used = (nvr_units * int(RACK_U["nvr_u"]) + switches * int(RACK_U["switch_u"])
            + panels * int(RACK_U["patch_panel_u"]) + int(RACK_U["power_u"]) + int(RACK_U["spare_u"]))
    fitting = [c for c in CABINETS if c >= used]
    return {"used_u": used, "cabinet_u": min(fitting) if fitting else None, "patch_panels": panels}


def corrugated_m(outdoor_cameras: int) -> float:
    return outdoor_cameras * CORRUGATED_PER_CAM


def build_bom(counts: Mapping[str, int], outdoor_cameras: int, runs: int, conduit_m: float,
              bins_count: int, bin_length_m: float, days: int, bitrate_mbps: float = BITRATE_MBPS,
              waste_pct: float = 10.0, tray_m: float = 0.0) -> dict:
    """Bảng vật tư đầy đủ. items: group, code, name, unit, qty, formula, assumed."""
    cameras = counts.get("camera_dome", 0) + counts.get("camera_body", 0)
    aps = counts.get("ap", 0)
    nvr = nvr_channels(cameras)
    sto = storage(cameras, days, bitrate_mbps)
    pw = poe(counts)
    devices = cameras + aps
    sw = switch_plan(devices)
    rj = rj45_count(runs)
    patch = patch_cord_count(runs)
    conduit = conduit_materials(conduit_m, waste_pct)
    cab = rack_size(nvr["units"], sw["count"], runs)
    ruot = corrugated_m(outdoor_cameras)

    items = [
        _item("NVR", "nvr", "Đầu ghi hình NVR", "đầu", nvr["units"],
              f"{cameras} camera x (1 + {NVR_SPARE:g}%) = {nvr['needed']} kênh, làm tròn lên bậc "
              f"{nvr['channels_per_unit']} kênh/đầu", ASSUMED["NVR"]),
        _item("HDD", "luu_tru", f"Ổ cứng {sto['disk_tb']:g} TB", "ổ", sto["disk_count"],
              f"{cameras} camera x {bitrate_mbps:g} Mbps x 86400 s x {days} ngày / 8 / 1e6 = "
              f"{sto['tb']:.2f} TB (= {sto['tib']:.2f} TiB); chọn số ổ ít nhất trong {MAX_BAYS} khay",
              ASSUMED["HDD"]),
        _item("SW-POE", "switch", f"Switch PoE {sw['ports_each']} cổng", "cái", sw["count"],
              f"({devices} thiết bị + 1 uplink) x (1 + {RJ45_SPARE:g}%) = {sw['needed']} cổng, làm tròn cỡ 8/16/24/48",
              ASSUMED["SW"]),
        _item("RACK", "tu_rack", f"Tủ rack {cab['cabinet_u'] or '?'}U", "tủ", 1 if cab["cabinet_u"] else 0,
              f"NVR {nvr['units']} x 2U + switch {sw['count']} x 1U + patch panel {cab['patch_panels']} x 1U "
              f"+ nguồn 1U + dự phòng 2U = {cab['used_u']}U, làm tròn lên cỡ tủ", ASSUMED["RACK"]),
        _item("CAT6", "cap", "Thùng cáp Cat6 305 m", "thùng", bins_count,
              f"xếp {runs} tuyến vào thùng {bin_length_m:g} m (first-fit giảm dần)", False),
        _item("RJ45", "dau_noi", "Hạt RJ45", "hạt", rj,
              f"{runs} tuyến x 2 đầu x (1 + {RJ45_SPARE:g}%), làm tròn lên", False),
        _item("PATCH", "day_nhay", "Dây nhảy (patch cord)", "dây", patch,
              f"{runs} tuyến x {PATCH_PER_RUN} dây/tuyến", ASSUMED["PATCH"]),
        _item("PVC", "ong", "Ống PVC luồn cáp cây 2,9 m", "cây", conduit["pipes"],
              f"{conduit_m:.1f} m đi ống x (1 + {waste_pct:g}%) / {PIPE_M:g} m, làm tròn lên", False),
        _item("CLIP", "ong", "Kẹp ống", "cái", conduit["clips"],
              f"{conduit_m:.1f} m đi ống / {CLIP_M:g} m mỗi kẹp, làm tròn lên", False),
        _item("JBOX", "ong", "Hộp nối", "hộp", conduit["junction_boxes"],
              f"{conduit_m:.1f} m đi ống / {JBOX_EVERY_M:g} m mỗi hộp, làm tròn lên", ASSUMED["PVC"]),
        _item("RUOT-GA", "ong", "Ruột gà ngoài trời", "m", round(ruot, 3),
              f"{outdoor_cameras} camera ngoài trời x {CORRUGATED_PER_CAM:g} m", ASSUMED["RUOT"]),
    ]
    if tray_m > 0:
        items.append(_item("MANG", "ong", "Máng cáp đoạn trục dày", "m", round(tray_m, 3),
                           "tổng chiều dài đoạn đi máng (cáp chung nhiều hơn ống D25 cho phép)", False))
    return {"items": items, "nvr": nvr, "storage": sto, "poe": pw, "switch": sw,
            "rack": cab, "rj45": rj, "patch_cords": patch, "conduit": conduit}


def _item(code: str, group: str, name: str, unit: str, qty, formula: str, assumed: bool) -> dict:
    return {"group": group, "code": code, "name": name, "unit": unit, "qty": qty,
            "formula": formula, "assumed": bool(assumed)}
