"""Sinh file thiết kế mẫu (đã áp dụng đề xuất, có tuyến cáp, thùng và vật tư) từ mặt bằng mẫu, bằng pipeline thật.

Chạy từ bất kỳ thư mục nào:
    python samples/make_designs.py

Quy trình (đúng thứ tự người dùng làm trên ứng dụng):
    mặt bằng mẫu (*.plan.json)  ->  build_proposal (đề xuất thiết bị)  ->  compute_cabling (tuyến, thùng, vật tư)
    ->  ghi *.design.json theo schemas/design.schema.json.

Tất định: cùng đầu vào cho cùng file. Biểu mẫu cố định bên dưới (trùng với biểu mẫu mặc định trong kiểm thử).
Thiết bị và vị trí chỉ là giả lập từ quy tắc, không phải hồ sơ thật. Không có dữ liệu cá nhân.

Script tự kiểm tra: mỗi file phải đạt design.schema.json và có số thiết bị khớp đề xuất. Sai thì thoát với mã 1.
"""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parent / "backend"
SCHEMA_PATH = BACKEND / "app" / "schemas" / "design.schema.json"

sys.path.insert(0, str(BACKEND))

from jsonschema import Draft202012Validator  # noqa: E402

from app.cabling.service import compute_cabling  # noqa: E402
from app.design.proposal import build_proposal  # noqa: E402

BASE_FORM = {
    "building_type": {"value": "nha_o", "assumed": False},
    "security_level": {"value": "trung_binh", "assumed": True},
    "outdoor_observe_areas": {"value": [], "assumed": True},
    "wifi_users": {"value": 20, "assumed": True},
    "ceiling_height_mm": {"value": 3000, "assumed": True},
    "rack_location": {"value": None, "assumed": True},
    "retention_days": {"value": 30, "assumed": True},
}

# (mặt bằng mẫu, tên file thiết kế, biểu mẫu)
TARGETS = [
    ("nha-o-1-tang.plan.json", "nha-o-1-tang.design.json", "nha_o"),
    ("showroom-2-tang.plan.json", "showroom-2-tang.design.json", "showroom"),
]


def form_for(building_type: str) -> dict:
    form = copy.deepcopy(BASE_FORM)
    form["building_type"] = {"value": building_type, "assumed": False}
    return form


def build_design(plan: dict, form: dict) -> dict:
    proposal = build_proposal(plan, copy.deepcopy(form))
    base = {
        "schema_version": "1.0",
        "plan_ref": plan["project"]["id"],
        "form_inputs": copy.deepcopy(form),
        "devices": proposal["devices"],
        "cable_runs": [],
        "bins": [],
    }
    result = compute_cabling(plan, base, form)
    base["cable_runs"] = result["runs"]
    base["bins"] = result["bins"]
    base["bom"] = result["bom"]
    return base


def check(design: dict, plan: dict, validator: Draft202012Validator) -> list[str]:
    problems = [f"{e.message} tại {list(e.absolute_path)}" for e in validator.iter_errors(design)][:5]
    if len(design["cable_runs"]) != len([d for d in design["devices"] if d["type"] != "rack"]):
        problems.append("số tuyến khác số thiết bị không phải rack")
    runs_ids = {r["id"] for r in design["cable_runs"]}
    for b in design["bins"]:
        missing = [rid for rid in b["cut_runs"] if rid not in runs_ids]
        if missing:
            problems.append(f"thùng {b['id']} trỏ tới tuyến không có: {missing}")
    if plan["project"]["id"] != design["plan_ref"]:
        problems.append("plan_ref không khớp mặt bằng")
    return problems


def main() -> int:
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema)
    failed = False
    for plan_name, out_name, building in TARGETS:
        plan = json.loads((HERE / plan_name).read_text(encoding="utf-8"))
        design = build_design(plan, form_for(building))
        problems = check(design, plan, validator)
        if problems:
            failed = True
            print(f"{out_name}: SAI", file=sys.stderr)
            for p in problems:
                print(f"  - {p}", file=sys.stderr)
            continue
        text = json.dumps(design, ensure_ascii=False, indent=2) + "\n"
        (HERE / out_name).write_text(text, encoding="utf-8", newline="\n")
        summary = design["bom"]["items"]
        print(f"{out_name}: {len(design['devices'])} thiết bị, {len(design['cable_runs'])} tuyến, "
              f"{len(design['bins'])} thùng, {len(text.encode('utf-8'))} byte, {len(summary)} dòng vật tư")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
