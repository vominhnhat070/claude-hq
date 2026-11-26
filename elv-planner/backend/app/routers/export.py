"""API xuất kết quả: DXF, Excel, PDF của phiên bản hiện tại, và danh sách định dạng khả dụng.

Hợp đồng (DATA.md mục 13): GET và POST không có body; POST cần CSRF như các POST khác. Chỉ chủ dự án và
admin (người khác nhận 404). Thiếu mặt bằng, thiết bị hoặc rack thì 409 tiếng Việt. Không ghi gì vào dự án.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.db import get_db
from app.db_models import User
from app.deps import get_current_user
from app.errors import AppError
from app.export import dxf as dxf_mod
from app.export import pdf as pdf_mod
from app.export import storage
from app.export import xlsx as xlsx_mod
from app.export.model import ExportModel, ExportUnavailable, check_available, load_model
from app.services import projects as svc
from app.settings import get_settings

logger = logging.getLogger("app.export")
router = APIRouter(prefix="/api/projects", tags=["export"])
LayerStyle = Literal["space", "underscore"]


def _model(project, user: User) -> ExportModel:
    try:
        return load_model(project, user.full_name)
    except ExportUnavailable as exc:
        raise AppError(409, str(exc)) from None


def _respond(db: Session, project_id: int, user: User, fmt: str, layer_style: str = "space"):
    project = svc.get_project_for_user(db, project_id, user)
    model = _model(project, user)
    if fmt == "dxf":
        data = dxf_mod.build_dxf(model, layer_style=layer_style)
    elif fmt == "xlsx":
        data = xlsx_mod.build_xlsx(model)
    else:
        data = pdf_mod.build_pdf(model)
    storage.purge_expired(retention_days=get_settings().retention_days)
    path = storage.write_export(project.id, data, fmt)
    name = storage.download_name(model.project_name, fmt, model.issued_on)
    logger.info("Đã xuất file", extra={"event": "export", "project_id": project.id, "format": fmt,
                                       "size_bytes": len(data)})
    return FileResponse(
        path,
        media_type=storage.MEDIA_TYPE[fmt],
        headers={"Content-Disposition": storage.content_disposition(name), "Cache-Control": "no-store"},
    )


@router.get("/{project_id}/export/summary")
def export_summary(
    project_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Ba định dạng và lý do khóa (nếu có). Tính cáp để phát hiện lỗi không đi được (không ghi gì)."""
    project = svc.get_project_for_user(db, project_id, user)
    current = project.current_version
    plan = current.plan_json if current is not None else None
    design = current.design_json if current is not None else None
    reason = check_available(plan, design)
    if reason is None:
        try:
            load_model(project, user.full_name)
        except ExportUnavailable as exc:
            reason = str(exc)
    return {
        "project_id": project.id,
        "generated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "formats": [{"format": fmt, "available": reason is None, "reason": reason}
                    for fmt in ("dxf", "xlsx", "pdf")],
    }


@router.get("/{project_id}/export/dxf")
@router.post("/{project_id}/export/dxf")
def export_dxf(
    project_id: int,
    layer_style: LayerStyle = Query(default="space"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _respond(db, project_id, user, "dxf", layer_style)


@router.get("/{project_id}/export/xlsx")
@router.post("/{project_id}/export/xlsx")
def export_xlsx(
    project_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _respond(db, project_id, user, "xlsx")


@router.get("/{project_id}/export/pdf")
@router.post("/{project_id}/export/pdf")
def export_pdf(
    project_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _respond(db, project_id, user, "pdf")
