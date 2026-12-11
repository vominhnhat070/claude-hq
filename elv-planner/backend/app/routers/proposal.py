"""API đề xuất thiết bị ELV: POST proposal (đề xuất theo mặt bằng và biểu mẫu đã lưu) và POST proposal/validate.

Thuần quy tắc, không tốn lượt AI. Không ghi gì vào dự án: muốn lưu phải PUT design (xem projects.py).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.db import get_db
from app.db_models import User
from app.deps import get_current_user
from app.design.proposal import NoPlanError, build_proposal, build_proposal_from_drawing, validate_devices
from app.errors import AppError
from app.services import projects as svc

router = APIRouter(prefix="/api/projects", tags=["proposal"])


class ProposalIn(BaseModel):
    """Đề xuất dựa trên mặt bằng và biểu mẫu đã lưu của dự án.

    from_drawing = true: lấy đúng thiết bị, rack đã vẽ trong bản vẽ DXF đã phân tích (không tự đề xuất vị trí)."""

    model_config = ConfigDict(extra="forbid")
    from_drawing: bool = False


class ValidateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    devices: list[dict] = Field(default_factory=list, max_length=500)


def _plan_of(project) -> dict:
    current = project.current_version
    if current is None:
        raise AppError(409, "Chưa có mặt bằng để đề xuất. Hãy nhập hoặc phân tích bản vẽ trước.")
    return current.plan_json


@router.post("/{project_id}/proposal")
def propose(
    project_id: int,
    body: ProposalIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    project = svc.get_project_for_user(db, project_id, user)
    plan = _plan_of(project)
    try:
        if body.from_drawing:
            layout = (project.analysis_json or {}).get("elv_layout")
            if not layout:
                raise AppError(409, "Chưa có thiết bị ELV đọc từ bản vẽ. Hãy phân tích file DXF có thiết bị "
                                    "(camera, AP, rack) trước.")
            return build_proposal_from_drawing(plan, layout)
        return build_proposal(plan, project.form_inputs_json)
    except NoPlanError as exc:
        raise AppError(409, str(exc)) from None


@router.post("/{project_id}/proposal/validate")
def validate(
    project_id: int,
    body: ValidateIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    project = svc.get_project_for_user(db, project_id, user)
    plan = _plan_of(project)
    return validate_devices(plan, body.devices)
