"""Rà soát độc lập dữ liệu xuất và bóc tách trên hai mẫu (nhà ở 1 tầng, showroom 2 tầng). Không cần server.

Nguyên tắc: các công thức ở đây được viết lại từ rules.json (đọc thô, không qua app.validation) và từ hình học
trong kết quả. Không gọi lại hàm của module đang kiểm (không dùng app.cabling.lengths, bins, bom để tính).
Hệ thống chỉ được gọi để lấy kết quả cần so: app.design.proposal, app.cabling.service, app.export.xlsx.

Số kỳ vọng cố định (regression) đã tính tay từ công thức, xem DATA.md mục 14.
"""

from __future__ import annotations

import copy
import io
import json
import math
from functools import lru_cache
from pathlib import Path

import pytest
from openpyxl import load_workbook

from app.cabling.service import compute_cabling
from app.design.proposal import build_proposal
from app.export.xlsx import build_xlsx
from tests.export_helpers import model_of
from tests.helpers import FORM_INPUTS, load_sample_plan
from tests.xlsx_formula_eval import Evaluator

RULES_PATH = Path(__file__).resolve().parents[1] / "app" / "config" / "rules.json"
RAW = json.loads(RULES_PATH.read_text(encoding="utf-8"))
NHA, SHOW = "nha-o-1-tang.plan.json", "showroom-2-tang.plan.json"
SHEET_SUM, SHEET_DET, SHEET_BIN = "Tổng hợp", "Chi tiết tuyến cáp", "Xếp thùng"
FIRST_ROW = 5


def R(*path):
    """Giá trị 'value' của một tham số trong rules.json, đọc thô."""
    node = RAW
    for key in path:
        node = node[key]
    return node["value"] if isinstance(node, dict) and "value" in node else node


# --- Công thức độc lập ------------------------------------------------------------------------------------------

def ceil_int(x: float) -> int:
    return math.ceil(round(x, 9))


def ceil_tenth_m(mm: float) -> float:
    return math.ceil(round(mm / 100.0, 9)) / 10.0


def nvr_expected(cameras: int) -> dict:
    needed = ceil_int(cameras * (1 + R("nvr", "spare_pct") / 100))
    steps = R("nvr", "channel_steps")
    if needed <= max(steps):
        return {"needed": needed, "units": 1, "per_unit": min(s for s in steps if s >= needed)}
    unit = R("nvr", "multi_unit_channels")
    return {"needed": needed, "units": ceil_int(needed / unit), "per_unit": unit}


def storage_expected(cameras: int, days: int) -> dict:
    tb = cameras * R("storage", "bitrate_mbps") * 86400 * days / 8 / 1e6
    options = []
    for size in R("storage", "disk_sizes_tb"):
        count = ceil_int(tb / size)
        if count <= R("storage", "max_bays"):
            options.append((count * size, count, -size, size))
    _, count, _, size = min(options)  # ít dung lượng nhất, rồi ít ổ nhất, rồi ổ lớn nhất
    return {"tb": tb, "tib": tb * 0.9095, "disk_tb": size, "disk_count": count}


def poe_expected(counts: dict) -> float:
    watts = R("poe", "watts_per_device")
    total = sum(counts.get(kind, 0) * watts[kind] for kind in watts)
    return total * (1 + R("poe", "spare_pct") / 100)


def switch_expected(devices: int) -> dict:
    needed = ceil_int((devices + 1) * (1 + R("materials", "rj45_spare_pct") / 100))
    steps = R("materials", "switch_port_steps")
    return {"count": 1, "ports": min(s for s in steps if s >= needed)}


def rack_expected(nvr_units: int, switches: int, runs: int) -> int:
    units = R("materials", "rack_units")
    panels = ceil_int(runs / units["patch_panel_ports"]) if runs else 0
    used = (nvr_units * units["nvr_u"] + switches * units["switch_u"] + panels * units["patch_panel_u"]
            + units["power_u"] + units["spare_u"])
    return min(c for c in R("rack", "cabinet_sizes_u") if c >= used)


def conduit_expected(conduit_m: float) -> dict:
    waste = R("cable", "waste_pct") / 100
    if conduit_m <= 0:
        return {"pipes": 0, "clips": 0, "junction": 0}
    return {
        "pipes": ceil_int(conduit_m * (1 + waste) / R("materials", "pvc_conduit_length_m")),
        "clips": ceil_int(conduit_m / R("materials", "clip_spacing_m")),
        "junction": ceil_int(conduit_m / R("materials", "junction_box_every_m")),
    }


def floor_elevations(plan: dict) -> dict:
    return {f["id"]: float(f["elevation_mm"]) for f in plan["floors"]}


def run_expected(run: dict, elev: dict, ceiling: float) -> dict:
    """Ngang = các đoạn trên cùng một tầng (quy tắc đã ghi: đoạn đổi tầng không tính vào ngang). Đứng = xuống thiết bị
    + trần tới rack + chênh cao tầng. Dự phòng 3000 + 500. Hao hụt 10% trên tổng, làm tròn lên 0,1 m.
    omitted = độ dài mặt bằng của các đoạn đổi tầng (không được tính ở đâu, xem DATA.md mục 14)."""
    pts = run["polyline_mm"]
    horizontal = 0.0
    omitted = 0.0
    climb = 0.0
    for a, b in zip(pts, pts[1:]):
        step = math.hypot(b["point"][0] - a["point"][0], b["point"][1] - a["point"][1])
        if a["floor_id"] == b["floor_id"]:
            horizontal += step
        else:
            omitted += step
            climb += abs(elev[a["floor_id"]] - elev[b["floor_id"]])
    drop = R("cable", "device_drop_mm")[{"camera_dome": "dome", "ap": "ap", "camera_body": "camera_body"}[run["device_type"]]]
    rack_drop = max(0.0, ceiling - R("rack", "default_height_mm"))
    vertical = drop + rack_drop + climb
    slack = R("cable", "rack_slack_mm") + R("cable", "device_slack_mm")
    total_mm = (horizontal + vertical + slack) * (1 + R("cable", "waste_pct") / 100)
    return {"h": horizontal, "v": vertical, "s": slack, "total_mm": total_mm, "total_m": ceil_tenth_m(total_mm),
            "climb": climb, "omitted": omitted}


def ffd_expected(totals: dict[str, float]) -> dict[str, int]:
    """Xếp thùng 305 m, giảm dần, first-fit. Trả về mã tuyến -> số thứ tự thùng."""
    cap = round(R("cable", "bin_length_m") * 10)
    items = sorted(((round(m * 10), rid) for rid, m in totals.items()), key=lambda it: (-it[0], it[1]))
    used: list[int] = []
    where: dict[str, int] = {}
    for tenths, rid in items:
        for index, value in enumerate(used):
            if value + tenths <= cap:
                used[index] += tenths
                where[rid] = index + 1
                break
        else:
            used.append(tenths)
            where[rid] = len(used)
    return where


def floor_offsets_expected(plan: dict) -> dict:
    """Dịch tầng khi xuất DXF (độc lập): xếp ngang, khoảng cách 3000 mm, góc trái dưới về gốc."""
    boxes = {}
    for fl in plan["floors"]:
        xs = [p[0] for r in fl["rooms"] for p in r["polygon"]] + [w[k][0] for w in fl["walls"] for k in ("p1", "p2")]
        ys = [p[1] for r in fl["rooms"] for p in r["polygon"]] + [w[k][1] for w in fl["walls"] for k in ("p1", "p2")]
        boxes[fl["id"]] = (min(xs), min(ys), max(xs), max(ys))
    width = max(b[2] - b[0] for b in boxes.values())
    step = width + 3000.0
    return {fl["id"]: (i * step - boxes[fl["id"]][0], -boxes[fl["id"]][1]) for i, fl in enumerate(plan["floors"])}


@lru_cache(maxsize=None)
def pipeline(name: str):
    """Quy trình người dùng: đề xuất -> áp dụng -> tính cáp. Trả về (mặt bằng, đề xuất, kết quả)."""
    plan = load_sample_plan(name)
    form = copy.deepcopy(FORM_INPUTS)
    prop = build_proposal(plan, form)
    design = {"schema_version": "1.0", "plan_ref": plan["project"]["id"], "form_inputs": form,
              "devices": prop["devices"], "cable_runs": [], "bins": []}
    return plan, prop, compute_cabling(plan, design, form)


def counts_of(devices: list[dict]) -> dict:
    out = {"camera_dome": 0, "camera_body": 0, "ap": 0}
    for d in devices:
        if d["type"] in out:
            out[d["type"]] += 1
    return out


# --- Số kỳ vọng cố định ------------------------------------------------------------------------------------------

EXPECTED = {
    NHA: {"cameras": 7, "aps": 5, "runs": 12, "total_m": 192.8, "longest_m": 22.2, "bins": 1, "nvr_channels": 16,
          "disk_tb": 10.0, "disk_count": 1, "poe_spare": 201.6, "switch_ports": 16, "rack_u": 9,
          "rj45": 29, "patch": 12, "pipes": 22, "clips": 71, "junction": 2},
    SHOW: {"cameras": 17, "aps": 10, "runs": 27, "total_m": 526.3, "longest_m": 28.6, "bins": 2, "nvr_channels": 32,
           "disk_tb": 12.0, "disk_count": 2, "poe_spare": 457.2, "switch_ports": 48, "rack_u": 9,
           "rj45": 65, "patch": 27, "pipes": 73, "clips": 240, "junction": 7},
}


@pytest.mark.parametrize("name", [NHA, SHOW])
def test_so_luong_thiet_bi_va_tong_cap_khop_so_ky_vong(name):
    _, prop, res = pipeline(name)
    exp = EXPECTED[name]
    counts = counts_of(prop["devices"])
    assert counts["camera_dome"] + counts["camera_body"] == exp["cameras"]
    assert counts["ap"] == exp["aps"]
    assert len(res["runs"]) == exp["runs"]
    assert res["summary"]["total_cable_m"] == pytest.approx(exp["total_m"], abs=1e-9)
    assert res["summary"]["longest_m"] == pytest.approx(exp["longest_m"], abs=1e-9)
    assert len(res["bins"]) == exp["bins"]


# --- NVR, ổ cứng, PoE, switch, tủ rack, vật tư -----------------------------------------------------------------

@pytest.mark.parametrize("name", [NHA, SHOW])
def test_nvr_o_cung_poe_switch_tu_rack_khop_cong_thuc_doc_lap(name):
    plan, prop, res = pipeline(name)
    exp = EXPECTED[name]
    counts = counts_of(prop["devices"])
    cameras = counts["camera_dome"] + counts["camera_body"]
    bom = res["bom"]

    nvr = nvr_expected(cameras)
    assert bom["nvr"]["needed"] == nvr["needed"]
    assert bom["nvr"]["channels_per_unit"] == nvr["per_unit"] == exp["nvr_channels"]
    assert bom["nvr"]["units"] == nvr["units"] == 1

    sto = storage_expected(cameras, FORM_INPUTS["retention_days"]["value"])
    assert bom["storage"]["tb"] == pytest.approx(sto["tb"], rel=1e-9)
    assert bom["storage"]["tib"] == pytest.approx(sto["tib"], rel=1e-3)
    assert bom["storage"]["disk_tb"] == sto["disk_tb"] == exp["disk_tb"]
    assert bom["storage"]["disk_count"] == sto["disk_count"] == exp["disk_count"]

    assert bom["poe"]["watts"] == pytest.approx(sum(counts[k] * R("poe", "watts_per_device")[k] for k in counts))
    assert bom["poe"]["watts_with_spare"] == pytest.approx(exp["poe_spare"], abs=1e-6)
    assert bom["poe"]["watts_with_spare"] == pytest.approx(poe_expected(counts), abs=1e-6)

    sw = switch_expected(cameras + counts["ap"])
    assert bom["switch"]["ports_each"] == sw["ports"] == exp["switch_ports"]
    assert bom["switch"]["count"] == sw["count"]

    runs = len(res["runs"])
    assert bom["rj45"] == ceil_int(runs * R("materials", "rj45_per_run") * (1 + R("materials", "rj45_spare_pct") / 100))
    assert bom["rj45"] == exp["rj45"]
    assert bom["patch_cords"] == runs * R("materials", "patch_cords_per_run") == exp["patch"]

    cab = rack_expected(nvr["units"], sw["count"], runs)
    assert bom["rack"]["cabinet_u"] == cab == exp["rack_u"]


@pytest.mark.parametrize("name", [NHA, SHOW])
def test_ong_pvc_kep_hop_noi_khop_cong_thuc_doc_lap(name):
    _, _, res = pipeline(name)
    exp = EXPECTED[name]
    conduit_m = res["bom"]["conduit"]["conduit_m"]
    want = conduit_expected(conduit_m)
    assert res["bom"]["conduit"]["pipes"] == want["pipes"] == exp["pipes"]
    assert res["bom"]["conduit"]["clips"] == want["clips"] == exp["clips"]
    assert res["bom"]["conduit"]["junction_boxes"] == want["junction"] == exp["junction"]
    # Ống = đoạn trục (hạ tầng) + đoạn đứng từ trần xuống thiết bị. Tính lại từ tuyến.
    elev = floor_elevations(load_sample_plan(name))
    ceiling = FORM_INPUTS["ceiling_height_mm"]["value"]
    down = sum(
        run_expected(r, elev, ceiling)["v"] - run_expected(r, elev, ceiling)["climb"]
        for r in res["runs"] if r["polyline_mm"] and r["tia_status"] != "khong_co_duong"
    ) / 1000.0
    assert conduit_m == pytest.approx(res["infrastructure"]["conduit_m"] + down, abs=0.01)


# --- Tuyến: ngang, đứng, dự phòng, hao hụt, làm tròn -------------------------------------------------------------

@pytest.mark.parametrize("name", [NHA, SHOW])
def test_tung_tuyen_ngang_dung_hao_hut_lam_tron_khop(name):
    plan, _, res = pipeline(name)
    elev = floor_elevations(plan)
    ceiling = float(FORM_INPUTS["ceiling_height_mm"]["value"])
    for run in res["runs"]:
        if run["tia_status"] == "khong_co_duong":
            continue
        exp = run_expected(run, elev, ceiling)
        assert run["horizontal_mm"] == pytest.approx(exp["h"], abs=0.01), run["id"]
        assert run["vertical_mm"] == pytest.approx(exp["v"], abs=0.01), run["id"]
        assert run["slack_mm"] == pytest.approx(exp["s"], abs=1e-9), run["id"]
        assert run["total_mm"] == pytest.approx(exp["total_mm"], abs=0.01), run["id"]
        assert run["total_m"] == pytest.approx(exp["total_m"], abs=1e-9), run["id"]


def test_tuyen_qua_tang_co_chenh_cao_3600_mm():
    plan, _, res = pipeline(SHOW)
    elev = floor_elevations(plan)
    ceiling = float(FORM_INPUTS["ceiling_height_mm"]["value"])
    climbing = [r for r in res["runs"] if len(set(r["polyline_floors"])) > 1]
    assert climbing, "mẫu showroom phải có tuyến qua hai tầng"
    for run in climbing:
        exp = run_expected(run, elev, ceiling)
        assert exp["climb"] == pytest.approx(3600.0)
        assert run["vertical_mm"] == pytest.approx(exp["v"], abs=0.01)


#: Khoảng lệch mặt bằng giữa điểm đi lên và điểm đi xuống của cầu thang/trục (mm), không được tính vào ngang.
#: Đo được 1376,8 mm trên 12 tuyến showroom (0,03 đến 0,21 m mỗi tuyến). Nhà ở không có tuyến qua tầng.
#: Đây là sai số đã biết (làm ngắn tuyến khoảng 1,5 m sau hao hụt). Ghi trong DATA.md mục 14.
KNOWN_OMITTED_MM = {NHA: 0.0, SHOW: 1376.8}


@pytest.mark.parametrize("name", [NHA, SHOW])
def test_doan_doi_tang_bi_bo_qua_dung_nhu_da_ghi_nhan(name):
    plan, _, res = pipeline(name)
    elev = floor_elevations(plan)
    ceiling = float(FORM_INPUTS["ceiling_height_mm"]["value"])
    omitted = 0.0
    crossings = 0
    for run in res["runs"]:
        if run["tia_status"] == "khong_co_duong":
            continue
        omitted += run_expected(run, elev, ceiling)["omitted"]
        crossings += sum(1 for a, b in zip(run["polyline_mm"], run["polyline_mm"][1:])
                         if a["floor_id"] != b["floor_id"])
    assert omitted == pytest.approx(KNOWN_OMITTED_MM[name], abs=0.5)
    if name == NHA:
        assert crossings == 0
    else:
        assert crossings == 12
        assert omitted / crossings < 300.0


# --- Thùng 305 m -------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("name", [NHA, SHOW])
def test_thung_305m_ffd_khop_va_khong_thung_nao_vuot(name):
    _, _, res = pipeline(name)
    totals = {r["id"]: r["total_m"] for r in res["runs"] if r["tia_status"] != "khong_co_duong"}
    want = ffd_expected(totals)
    assert len(res["bins"]) == max(want.values())
    assert len(res["bins"]) >= math.ceil(sum(totals.values()) / 305.0 - 1e-9)  # cận dưới
    seen: list[str] = []
    for b in res["bins"]:
        used = sum(r["length_m"] for r in b["runs"])
        assert used <= 305.0 + 1e-9, b["id"]
        assert b["used_mm"] == pytest.approx(used * 1000.0, abs=0.01)
        assert b["remaining_m"] == pytest.approx(round(305.0 - used, 1), abs=1e-9)
        for r in b["runs"]:
            assert want[r["run_id"]] == b["index"], r["run_id"]
            seen.append(r["run_id"])
    assert sorted(seen) == sorted(totals), "mỗi tuyến đúng một thùng, không thiếu, không trùng"
    for run in res["runs"]:
        if run["id"] in totals:
            assert run["bin_id"] == f"BIN-{want[run['id']]:02d}"


@pytest.mark.parametrize("name", [NHA, SHOW])
def test_tuyen_khong_dung_thung_bo_qua_va_cat_dung_thung_tong(name):
    _, _, res = pipeline(name)
    total_bins = sum(sum(r["length_m"] for r in b["runs"]) for b in res["bins"])
    total_runs = sum(r["total_m"] for r in res["runs"] if r["tia_status"] != "khong_co_duong")
    assert total_bins == pytest.approx(total_runs, abs=1e-6)
    assert res["summary"]["total_cable_m"] == pytest.approx(round(total_runs, 1), abs=1e-9)


# --- TIA ----------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("name", [NHA, SHOW])
def test_tia_longest_va_trang_thai_theo_nguong(name):
    _, _, res = pipeline(name)
    longest = max(res["runs"], key=lambda r: r["total_m"])
    assert res["tia"]["longest"]["run_id"] == longest["id"]
    assert res["tia"]["longest"]["length_m"] == pytest.approx(longest["total_m"], abs=1e-9)
    for run in res["runs"]:
        m = run["total_m"]
        if m > 90:
            assert run["tia_status"] == "vuot_90m"
        elif m >= 80:
            assert run["tia_status"] in ("canh_bao", "dat_chuan")
        else:
            assert run["tia_status"] == "dat_chuan"
    assert res["tia"]["ok"] is True


# --- Excel: giá trị và công thức khớp dữ liệu độc lập ----------------------------------------------------------

def _workbook(name: str):
    plan = load_sample_plan(name)
    data = build_xlsx(model_of(plan))
    wb = load_workbook(io.BytesIO(data))
    return wb, Evaluator(wb, SHEET_SUM)


def _summary_row(ws, label: str) -> int:
    matches = [r for r in range(1, ws.max_row + 1) if ws.cell(r, 1).value == label]
    assert len(matches) == 1, f"nhãn '{label}' xuất hiện {len(matches)} lần"
    return matches[0]


@pytest.mark.parametrize("name", [NHA, SHOW])
def test_excel_chi_tiet_tuyen_khop_du_lieu_doc_lap(name):
    plan, _, res = pipeline(name)
    wb, ev = _workbook(name)
    ws = wb[SHEET_DET]
    elev = floor_elevations(plan)
    ceiling = float(FORM_INPUTS["ceiling_height_mm"]["value"])
    by_id = {r["id"]: r for r in res["runs"]}
    last = FIRST_ROW + len(res["runs"]) - 1
    for row in range(FIRST_ROW, last + 1):
        run = by_id[ws.cell(row, 2).value]
        exp = run_expected(run, elev, ceiling)
        assert ws[f"F{row}"].value == pytest.approx(exp["h"] / 1000.0, abs=1e-6)
        assert ws[f"G{row}"].value == pytest.approx(exp["v"] / 1000.0, abs=1e-6)
        assert ws[f"H{row}"].value == pytest.approx(exp["s"] / 1000.0, abs=1e-6)
        assert ws[f"I{row}"].value == pytest.approx(0.10)
        assert ev.value(SHEET_DET, f"J{row}") == pytest.approx(exp["total_mm"] / 1000.0, abs=1e-6)
        assert ev.value(SHEET_DET, f"K{row}") == pytest.approx(exp["total_m"], abs=1e-9)


@pytest.mark.parametrize("name", [NHA, SHOW])
def test_excel_tong_hop_va_thiet_bi_khop_doc_lap(name):
    plan, prop, res = pipeline(name)
    exp = EXPECTED[name]
    wb, ev = _workbook(name)
    ws = wb[SHEET_SUM]
    counts = counts_of(prop["devices"])
    cameras = counts["camera_dome"] + counts["camera_body"]
    sto = storage_expected(cameras, FORM_INPUTS["retention_days"]["value"])

    def val(label: str):
        return ev.value(SHEET_SUM, f"B{_summary_row(ws, label)}")

    assert val("Số camera") == cameras
    assert val("Số AP wifi") == counts["ap"]
    assert val("Số tuyến cáp") == len(res["runs"])
    assert val("Tổng chiều dài cáp") == pytest.approx(exp["total_m"], abs=1e-6)
    assert val("Tuyến dài nhất") == pytest.approx(exp["longest_m"], abs=1e-6)
    assert val("Kết luận TIA") == "Đạt giới hạn"
    assert val("Số thùng cáp 305 m") == exp["bins"]
    assert val("NVR: số kênh cần") == nvr_expected(cameras)["needed"]
    assert val("NVR: số đầu ghi") == 1
    assert val("Ổ cứng cần") == exp["disk_count"]
    assert val("Dung lượng ghi hình (TB, thập phân)") == pytest.approx(sto["tb"], rel=1e-9)
    assert val("Dung lượng ghi hình (TiB)") == pytest.approx(sto["tib"], rel=1e-3)
    assert val("Hạt RJ45") == exp["rj45"]
    assert val("Ống PVC luồn cáp (cây 2,9 m)") == exp["pipes"]
    assert val("Kẹp ống") == exp["clips"]
    assert val("Hộp nối") == exp["junction"]
    assert val("Công suất PoE (có dự phòng)") == pytest.approx(exp["poe_spare"], abs=1e-6)
    assert val("Tủ rack") == f"{exp['rack_u']}U"


@pytest.mark.parametrize("name", [NHA, SHOW])
def test_excel_thung_khop_ffd_doc_lap(name):
    _, _, res = pipeline(name)
    wb, ev = _workbook(name)
    ws = wb[SHEET_BIN]
    totals = {r["id"]: r["total_m"] for r in res["runs"] if r["tia_status"] != "khong_co_duong"}
    want = ffd_expected(totals)
    rows = [r for r in range(FIRST_ROW, ws.max_row + 1) if ws.cell(r, 2).value]
    for r in rows:
        rid = ws.cell(r, 2).value
        assert ws.cell(r, 1).value == f"BIN-{want[rid]:02d}"
        assert ws.cell(r, 3).value == pytest.approx(totals[rid], abs=1e-9)
    for b in res["bins"]:
        row = next(r for r in range(FIRST_ROW, FIRST_ROW + len(res["bins"]) + 1)
                   if ws.cell(r, 7).value == b["id"])
        assert ev.value(SHEET_BIN, f"H{row}") == len(b["runs"])
        used = sum(r["length_m"] for r in b["runs"])
        assert ev.value(SHEET_BIN, f"I{row}") == pytest.approx(used, abs=1e-6)
        assert ev.value(SHEET_BIN, f"J{row}") == pytest.approx(305.0 - used, abs=1e-6)


# --- Mẫu giữ đúng số liệu ------------------------------------------------------------------------------------------

@pytest.mark.parametrize("name", [NHA, SHOW])
def test_du_lieu_bieu_mau_khop_pipeline(name):
    """File mẫu design.json (sinh bởi samples/make_designs.py) phải bằng pipeline hiện tại. Không lệch âm thầm."""
    sample = json.loads((Path(__file__).resolve().parents[2] / "samples" / name.replace(".plan.json", ".design.json"))
                        .read_text(encoding="utf-8"))
    _, _, res = pipeline(name)
    assert [r["id"] for r in sample["cable_runs"]] == [r["id"] for r in res["runs"]]
    for mine, theirs in zip(sample["cable_runs"], res["runs"]):
        assert mine["total_m"] == theirs["total_m"]
        assert mine["bin_id"] == theirs["bin_id"]
    assert sample["bins"] == res["bins"]
    assert sample["bom"] == res["bom"]
