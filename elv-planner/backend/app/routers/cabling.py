"""API cáp mạng: POST /api/projects/{id}/cabling tính tuyến, thùng và vật tư. Không ghi gì, không dùng AI.

Lưu kết quả bằng PUT /api/projects/{id} với {design: {cable_runs, bins, bom, ...}} (kiểm tra theo design.schema.json).
Hợp đồng không đổi: xem DATA.md mục 12.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.cabling import service
from app.db import get_db
from app.db_models import User
from app.deps import get_current_user
from app.errors import AppError
from app.services import projects as svc

router = APIRouter(prefix="/api/projects", tags=["cabling"])


class RunOverride(BaseModel):
    """Sửa tay một tuyến. Chỉ ba thành phần chiều dài, đơn vị mm."""

    model_config = ConfigDict(extra="forbid")
    horizontal_mm: float | None = Field(default=None, ge=0, le=1_000_000)
    vertical_mm: float | None = Field(default=None, ge=0, le=1_000_000)
    slack_mm: float | None = Field(default=None, ge=0, le=1_000_000)


class CablingIn(BaseModel):
    """Đầu vào POST cabling. Không nhận thiết bị hay mặt bằng: dùng dữ liệu đã lưu của dự án."""

    model_config = ConfigDict(extra="forbid")
    overrides: dict[str, RunOverride] | None = Field(default=None, max_length=500)


def _design_and_plan(project) -> tuple[dict, dict]:
    current = project.current_version
    if current is None or current.design_json is None:
        raise AppError(409, "Chưa có thiết bị để đi cáp. Hãy đề xuất và lưu thiết bị trước.")
    return current.plan_json, current.design_json


@router.post("/{project_id}/cabling")
def compute(
    project_id: int,
    body: CablingIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    project = svc.get_project_for_user(db, project_id, user)
    plan, design = _design_and_plan(project)
    overrides = None
    if body.overrides is not None:
        overrides = {run_id: row.model_dump(exclude_none=True) for run_id, row in body.overrides.items()}
    try:
        return service.compute_cabling(plan, design, project.form_inputs_json, overrides=overrides,
                                       trays=svc.drawn_trays(project))
    except service.CablingError as exc:
        raise AppError(409, str(exc)) from None
    except service.OverrideError as exc:
        raise AppError(422, str(exc)) from None
