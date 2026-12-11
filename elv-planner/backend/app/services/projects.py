"""Nghiệp vụ dự án: quyền truy cập, phiên bản bất biến, tuần tự hóa dữ liệu trả về."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, selectinload

from app.db_models import Project, ProjectVersion, User
from app.errors import AppError
from app.settings import get_settings
from app.validation import RULES_VERSION

NOT_FOUND = "Không tìm thấy dự án."


def iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.isoformat().replace("+00:00", "Z")


def new_plan(name: str) -> dict:
    """Mặt bằng tối thiểu khi tạo dự án mới. Đủ để khớp plan.schema.json."""
    return {
        "schema_version": "1.0",
        "project": {
            "id": "P" + uuid.uuid4().hex[:12],
            "name": name,
            "unit": "mm",
            "ceiling_height_mm": 3000,
            "north_deg": 0,
            "assumed_fields": ["ceiling_height_mm", "north_deg"],
        },
        "floors": [{"id": "T1", "name": "Tầng 1", "elevation_mm": 0, "rooms": [], "walls": []}],
    }


def get_project_for_user(db: Session, project_id: int, user: User) -> Project:
    """Trả về dự án nếu người dùng là chủ hoặc admin. Không có quyền thì 404 để không lộ sự tồn tại."""
    project = db.scalar(
        select(Project)
        .where(Project.id == project_id, Project.deleted_at.is_(None))
        .options(selectinload(Project.current_version), selectinload(Project.owner))
    )
    if project is None:
        raise AppError(404, NOT_FOUND)
    if user.role != "admin" and project.owner_id != user.id:
        raise AppError(404, NOT_FOUND)
    return project


def list_projects(db: Session, user: User, mine_only: bool) -> list[Project]:
    query = (
        select(Project)
        .where(Project.deleted_at.is_(None))
        .options(selectinload(Project.current_version), selectinload(Project.owner))
        .order_by(Project.updated_at.desc(), Project.id.desc())
    )
    if user.role != "admin" or mine_only:
        query = query.where(Project.owner_id == user.id)
    return list(db.scalars(query).all())


def next_version_no(db: Session, project_id: int) -> int:
    current_max = db.scalar(
        select(func.max(ProjectVersion.version_no)).where(ProjectVersion.project_id == project_id)
    )
    return (current_max or 0) + 1


def create_version(
    db: Session,
    project: Project,
    plan: dict,
    design: dict | None,
    user: User,
    note: str | None = None,
) -> ProjectVersion:
    version = ProjectVersion(
        project_id=project.id,
        version_no=next_version_no(db, project.id),
        plan_json=plan,
        design_json=design,
        rules_version=RULES_VERSION,
        note=note,
        created_by=user.id,
    )
    db.add(version)
    db.flush()
    project.current_version = version
    prune_versions(db, project.id, current_id=version.id, keep=get_settings().max_versions_per_project)
    return version


def prune_versions(db: Session, project_id: int, current_id: int, keep: int) -> int:
    """Giữ tối đa `keep` phiên bản. Xóa bản cũ nhất, không bao giờ xóa bản hiện tại. Trả về số bản đã xóa."""
    rows = db.execute(
        select(ProjectVersion.id, ProjectVersion.version_no)
        .where(ProjectVersion.project_id == project_id)
        .order_by(ProjectVersion.version_no.asc())
    ).all()
    excess = len(rows) - max(1, keep)
    if excess <= 0:
        return 0
    victims = [row.id for row in rows if row.id != current_id][:excess]
    if not victims:
        return 0
    db.execute(delete(ProjectVersion).where(ProjectVersion.id.in_(victims)))
    return len(victims)


def drawn_trays(project: Project) -> list[dict] | None:
    """Máng cáp đọc từ bản vẽ DXF đã phân tích ([{floor_id, points}]), hoặc None khi không có."""
    layout = (getattr(project, "analysis_json", None) or {}).get("elv_layout")
    trays = layout.get("trays") if isinstance(layout, dict) else None
    return trays or None


def summary(project: Project) -> dict:
    plan = project.current_version.plan_json if project.current_version else None
    return {
        "id": project.id,
        "name": project.name,
        "building_type": project.building_type,
        "floors": len(plan["floors"]) if plan else 0,
        "updated_at": iso(project.updated_at),
        "owner": project.owner.full_name,
    }


def detail(project: Project) -> dict:
    version = project.current_version
    return {
        "id": project.id,
        "name": project.name,
        "building_type": project.building_type,
        "status": project.status,
        "owner": project.owner.full_name,
        "current_version": version.version_no if version else None,
        "plan": version.plan_json if version else None,
        "design": version.design_json if version else None,
        "form_inputs": project.form_inputs_json,
        "analysis": project.analysis_json,
        "created_at": iso(project.created_at),
        "updated_at": iso(project.updated_at),
    }


def version_row(version: ProjectVersion, current_id: int | None) -> dict:
    return {
        "version_no": version.version_no,
        "created_at": iso(version.created_at),
        "created_by": version.creator.full_name,
        "rules_version": version.rules_version,
        "note": version.note,
        "is_current": version.id == current_id,
    }


def list_versions(db: Session, project: Project) -> list[ProjectVersion]:
    return list(
        db.scalars(
            select(ProjectVersion)
            .where(ProjectVersion.project_id == project.id)
            .options(selectinload(ProjectVersion.creator))
            .order_by(ProjectVersion.version_no.desc())
        ).all()
    )


def get_version(db: Session, project: Project, version_no: int) -> ProjectVersion:
    version = db.scalar(
        select(ProjectVersion).where(
            ProjectVersion.project_id == project.id, ProjectVersion.version_no == version_no
        )
    )
    if version is None:
        raise AppError(404, "Không tìm thấy phiên bản này.")
    return version
