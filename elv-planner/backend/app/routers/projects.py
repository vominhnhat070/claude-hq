"""API dự án: danh sách, tạo, xem, sửa, xóa mềm, nhân bản, phiên bản, file tải lên."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.api_models import ProjectCreateIn, ProjectUpdateIn
from app.db import get_db
from app.db_models import Project, User
from app.deps import get_current_user
from app.errors import AppError
from app.analysis.samples import is_sample_file
from app.services import analysis_store, audit, projects as svc
from app.services.uploads import purge_project_uploads, uploads_dir
from app.design.proposal import validate_devices
from app.validation import validate_design, validate_form_inputs, validate_plan

router = APIRouter(prefix="/api/projects", tags=["projects"])


@router.get("")
def list_projects(
    mine: int = Query(default=0, ge=0, le=1),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    rows = svc.list_projects(db, user, mine_only=bool(mine))
    return [svc.summary(p) for p in rows]


@router.post("", status_code=201)
def create_project(
    body: ProjectCreateIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    name = body.name.strip()
    if not name:
        raise AppError(422, "Tên dự án không được để trống.")
    project = Project(owner_id=user.id, name=name[:200], building_type=body.building_type)
    db.add(project)
    db.flush()
    plan = svc.new_plan(name)
    validate_plan(plan)
    svc.create_version(db, project, plan, None, user)
    audit.record(db, "project.create", "project", project.id, user.id)
    db.commit()
    db.refresh(project)
    return svc.detail(project)


@router.get("/{project_id}")
def get_project(
    project_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return svc.detail(svc.get_project_for_user(db, project_id, user))


@router.put("/{project_id}")
def update_project(
    project_id: int,
    body: ProjectUpdateIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    project = svc.get_project_for_user(db, project_id, user)
    fields = body.model_fields_set
    current = project.current_version

    if "name" in fields:
        name = (body.name or "").strip()
        if not name:
            raise AppError(422, "Tên dự án không được để trống.")
        project.name = name

    if "form_inputs" in fields:
        if body.form_inputs is None:
            project.form_inputs_json = None
        else:
            validate_form_inputs(body.form_inputs)
            project.form_inputs_json = body.form_inputs

    new_plan = current.plan_json if current else None
    new_design = current.design_json if current else None
    if "plan" in fields:
        if body.plan is None:
            raise AppError(422, "Mặt bằng không được để trống.")
        validate_plan(body.plan)
        new_plan = body.plan
    if "design" in fields:
        if body.design is not None:
            validate_design(body.design)
            # Ràng buộc cứng phía server: camera không vào phòng cấm, không trên tường, phải trong mặt bằng.
            if new_plan is not None and body.design["devices"]:
                hard = validate_devices(new_plan, body.design["devices"])["errors"]
                if hard:
                    raise AppError(422, hard[0]["message"])
        new_design = body.design

    if "analysis" in fields:
        # Chỉ đổi xác nhận cảnh báo và tỉ lệ. Không tạo phiên bản mặt bằng mới.
        if body.analysis is None:
            raise AppError(422, "Thiếu nội dung cập nhật phân tích.")
        if project.analysis_json is None:
            raise AppError(422, "Chưa có kết quả phân tích để cập nhật. Hãy phân tích bản vẽ trước.")
        project.analysis_json = analysis_store.apply_patch(
            project.analysis_json, body.analysis.confirmed_ids, body.analysis.mm_per_px
        )

    plan_changed = current is None or new_plan != current.plan_json
    design_changed = current is None or new_design != current.design_json
    if plan_changed or design_changed:
        svc.create_version(db, project, new_plan, new_design, user)
        audit.record(db, "project.version", "project", project.id, user.id)
    audit.record(db, "project.update", "project", project.id, user.id)
    db.commit()
    db.refresh(project)
    return svc.detail(project)


@router.delete("/{project_id}", status_code=204)
def delete_project(
    project_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    project = svc.get_project_for_user(db, project_id, user)
    pid = project.id
    project.deleted_at = datetime.now(timezone.utc)
    audit.record(db, "project.delete", "project", pid, user.id)
    db.commit()
    # Xóa file sau khi commit: nếu commit lỗi thì file vẫn còn và dự án vẫn nguyên.
    purge_project_uploads(uploads_dir(), pid)
    return Response(status_code=204)


@router.post("/{project_id}/duplicate", status_code=201)
def duplicate_project(
    project_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    source = svc.get_project_for_user(db, project_id, user)
    copy_name = f"{source.name} (bản sao)"[:200]
    copy = Project(
        owner_id=user.id,
        name=copy_name,
        building_type=source.building_type,
        form_inputs_json=source.form_inputs_json,
    )
    db.add(copy)
    db.flush()
    if source.current_version is not None:
        svc.create_version(
            db,
            copy,
            source.current_version.plan_json,
            source.current_version.design_json,
            user,
            note=f"Nhân bản từ dự án {source.id}",
        )
    else:
        svc.create_version(db, copy, svc.new_plan(copy_name), None, user)
    audit.record(db, "project.duplicate", "project", copy.id, user.id, {"from": source.id})
    db.commit()
    db.refresh(copy)
    return svc.detail(copy)


@router.get("/{project_id}/versions")
def list_versions(
    project_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    project = svc.get_project_for_user(db, project_id, user)
    current_id = project.current_version_id
    return [svc.version_row(v, current_id) for v in svc.list_versions(db, project)]


@router.post("/{project_id}/versions/{version_no}/restore")
def restore_version(
    project_id: int,
    version_no: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    project = svc.get_project_for_user(db, project_id, user)
    target = svc.get_version(db, project, version_no)
    svc.create_version(
        db,
        project,
        target.plan_json,
        target.design_json,
        user,
        note=f"Khôi phục từ phiên bản {version_no}",
    )
    audit.record(db, "version.restore", "project", project.id, user.id, {"from": version_no})
    db.commit()
    db.refresh(project)
    return svc.detail(project)


@router.delete("/{project_id}/files", status_code=204)
def delete_uploads(
    project_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    project = svc.get_project_for_user(db, project_id, user)
    pid = project.id
    # Phân tích từ file đã xóa không còn xem trước được. Phân tích từ bản vẽ mẫu thì giữ lại.
    if project.analysis_json is not None and not is_sample_file(project.analysis_json.get("file_id", "")):
        project.analysis_json = None
    audit.record(db, "project.files_delete", "project", pid, user.id)
    db.commit()
    purge_project_uploads(uploads_dir(), pid)
    return Response(status_code=204)
