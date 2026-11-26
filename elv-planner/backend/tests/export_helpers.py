"""Dựng mô hình xuất trực tiếp từ mặt bằng mẫu (không qua HTTP), dùng chung cho test xuất DXF, Excel, PDF."""

from __future__ import annotations

import copy
from datetime import date
from types import SimpleNamespace

from app.design.proposal import build_proposal
from app.export.model import load_model
from tests.helpers import FORM_INPUTS, load_sample_plan

NHA_O_NAME = "Nhà ở mẫu"


def design_for(plan: dict, form_inputs: dict | None = None, devices: list | None = None) -> dict:
    form = copy.deepcopy(form_inputs or FORM_INPUTS)
    if devices is None:
        devices = build_proposal(plan, form)["devices"]
    return {
        "schema_version": "1.0",
        "plan_ref": plan["project"]["id"],
        "form_inputs": form,
        "devices": devices,
        "cable_runs": [],
        "bins": [],
    }


def project_of(plan: dict, design: dict | None, name: str = NHA_O_NAME, pid: int = 7,
               address: str | None = None) -> SimpleNamespace:
    if address is not None:
        plan = copy.deepcopy(plan)
        plan["project"]["address"] = address
    current = SimpleNamespace(plan_json=plan, design_json=design)
    return SimpleNamespace(id=pid, name=name, current_version=current,
                           form_inputs_json=copy.deepcopy(FORM_INPUTS))


def model_of(plan: dict | None = None, *, author: str = "Nguyễn Văn Kỹ thuật", address: str | None = None,
             today: date = date(2026, 11, 20), devices: list | None = None, name: str = NHA_O_NAME):
    plan = plan if plan is not None else load_sample_plan("nha-o-1-tang.plan.json")
    design = design_for(plan, devices=devices)
    project = project_of(plan, design, name=name, address=address)
    return load_model(project, author, today=today)
