"""Schema và tính nhất quán dữ liệu: rules.json, design.schema.json, file mẫu samples/*.design.json.

- rules.json khớp rules.schema.json (draft 2020-12, không thêm trường lạ).
- Mỗi tham số có nguồn và cờ giả định nhất quán: nguồn ghi "giả định" thì assumed phải true, và ngược lại.
- design.schema.json: mọi mảng có maxItems; từ chối trường lạ và số phần tử quá lớn.
- Hai file mẫu design hợp lệ với schema và bằng đúng kết quả của samples/make_designs.py (không lệch âm thầm).
"""

from __future__ import annotations

import copy
import importlib.util
import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent
SCHEMAS = BACKEND / "app" / "schemas"
RULES_PATH = BACKEND / "app" / "config" / "rules.json"
DESIGN_SCHEMA = json.loads((SCHEMAS / "design.schema.json").read_text(encoding="utf-8"))
RULES_SCHEMA = json.loads((SCHEMAS / "rules.schema.json").read_text(encoding="utf-8"))
RULES = json.loads(RULES_PATH.read_text(encoding="utf-8"))
SAMPLE_DESIGNS = ["nha-o-1-tang.design.json", "showroom-2-tang.design.json"]


def _design_validator() -> Draft202012Validator:
    return Draft202012Validator(DESIGN_SCHEMA)


def _sample(name: str) -> dict:
    return json.loads((ROOT / "samples" / name).read_text(encoding="utf-8"))


def _walk(node, path="$"):
    """Duyệt mọi nút trong schema, trả về (đường dẫn, nút) cho từng node dict."""
    if isinstance(node, dict):
        yield path, node
        for key, value in node.items():
            yield from _walk(value, f"{path}.{key}")
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from _walk(value, f"{path}[{index}]")


# --- rules.json -------------------------------------------------------------------------------------------------

def test_rules_khop_rules_schema():
    Draft202012Validator.check_schema(RULES_SCHEMA)
    errors = sorted(Draft202012Validator(RULES_SCHEMA).iter_errors(RULES), key=lambda e: list(e.absolute_path))
    assert not errors, [f"{list(e.absolute_path)}: {e.message}" for e in errors[:5]]


def _leaves():
    for path, node in _walk(RULES):
        if "value" in node and "source" in node and "assumed" in node:
            yield path, node


def test_moi_tham_so_co_nguon_va_co_gia_dinh_nhat_quan():
    bad = []
    for path, node in _leaves():
        says_assumed = "giả định" in str(node["source"]).lower()
        if says_assumed != bool(node["assumed"]):
            bad.append((path, node["source"], node["assumed"]))
    assert not bad, bad


def test_moi_tham_so_co_don_vi_va_ghi_chu():
    missing = [path for path, node in _leaves() if not str(node.get("unit", "")).strip() or not str(node.get("note", "")).strip()]
    assert not missing, missing


# --- design.schema.json -----------------------------------------------------------------------------------------

def test_design_schema_hop_le_va_moi_mang_co_gioi_han_so_phan_tu():
    Draft202012Validator.check_schema(DESIGN_SCHEMA)
    unbounded = []
    for path, node in _walk(DESIGN_SCHEMA):
        if node.get("type") == "array" and "maxItems" not in node and "prefixItems" not in node:
            unbounded.append(path)
    assert not unbounded, unbounded


@pytest.mark.parametrize("name", SAMPLE_DESIGNS)
def test_file_mau_design_hop_le_schema(name):
    errors = sorted(_design_validator().iter_errors(_sample(name)), key=lambda e: list(e.absolute_path))
    assert not errors, [f"{list(e.absolute_path)}: {e.message}" for e in errors[:5]]


@pytest.mark.parametrize("name", SAMPLE_DESIGNS)
def test_file_mau_khop_so_thiet_bi_tuyen_va_thung(name):
    d = _sample(name)
    non_rack = [x for x in d["devices"] if x["type"] != "rack"]
    assert len(d["cable_runs"]) == len(non_rack)
    run_ids = {r["id"] for r in d["cable_runs"]}
    for b in d["bins"]:
        assert set(b["cut_runs"]) <= run_ids
    cut = [rid for b in d["bins"] for rid in b["cut_runs"]]
    assert sorted(cut) == sorted(run_ids), "mỗi tuyến đúng một thùng"
    assert isinstance(d["plan_ref"], str) and d["plan_ref"]


def test_file_mau_sinh_lai_giong_het_file_da_luu():
    spec = importlib.util.spec_from_file_location("make_designs", ROOT / "samples" / "make_designs.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    for plan_name, out_name, building in mod.TARGETS:
        plan = json.loads((ROOT / "samples" / plan_name).read_text(encoding="utf-8"))
        fresh = mod.build_design(plan, mod.form_for(building))
        saved = _sample(out_name)
        assert fresh == saved, f"{out_name} lệch so với make_designs.py, chạy lại script"


def _base_design() -> dict:
    return copy.deepcopy(_sample("nha-o-1-tang.design.json"))


@pytest.mark.parametrize("mutate, why", [
    (lambda d: d.update({"ten_la": 1}), "trường lạ ở gốc"),
    (lambda d: d["devices"][0].update({"ten_la": 1}), "trường lạ trong thiết bị"),
    (lambda d: d["devices"].extend([copy.deepcopy(d["devices"][0])] * 500), "quá 500 thiết bị"),
    (lambda d: d["cable_runs"].extend([copy.deepcopy(d["cable_runs"][0])] * 500), "quá 500 tuyến"),
    (lambda d: d["cable_runs"][0].update({"polyline_mm": [{"floor_id": "F1", "point": [0, 0]}] * 2001}),
     "polyline_mm quá 2000 điểm"),
    (lambda d: d["bins"].extend([copy.deepcopy(d["bins"][0])] * 500), "quá 500 thùng"),
    (lambda d: d["bom"]["items"].extend([copy.deepcopy(d["bom"]["items"][0])] * 200), "bom quá 200 dòng"),
    (lambda d: d["cable_runs"][0].update({"tia_status": "lạ"}), "tia_status ngoài danh sách"),
    (lambda d: d["form_inputs"]["wifi_users"].update({"value": -1}), "số người âm"),
])
def test_schema_tu_choi_du_lieu_sai(mutate, why):
    d = _base_design()
    mutate(d)
    assert list(_design_validator().iter_errors(d)), f"phải bị từ chối: {why}"


def test_schema_bom_thieu_items_bi_tu_choi():
    d = _base_design()
    d["bom"] = {"nvr": {}}
    assert list(_design_validator().iter_errors(d))


def test_schema_bom_cho_phep_cac_nhom_khac():
    d = _base_design()
    d["bom"]["extra_group"] = {"x": 1}
    assert not list(_design_validator().iter_errors(d))


@pytest.mark.parametrize("name, plan_name", [
    ("showroom-2-tang.design.json", "showroom-2-tang.plan.json"),
    ("nha-o-1-tang.design.json", "nha-o-1-tang.plan.json"),
])
def test_body_luu_mau_nho_hon_25_phan_tram_gioi_han_2mb(name, plan_name):
    """PUT /api/projects/{id} gửi cả mặt bằng và thiết kế (giới hạn api_json_max_kb = 2048). Mẫu lớn nhất đang dùng
    khoảng 3 phần trăm. Ngưỡng 25 phần trăm để báo sớm khi dữ liệu phình ra (xem DATA.md mục 14)."""
    limit = 2048 * 1024
    design = _sample(name)
    plan = _sample(plan_name)
    body = json.dumps({"design": design, "plan": plan}, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    assert len(body) < 0.25 * limit, len(body)
