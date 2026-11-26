"""API quản trị người dùng. Chỉ admin."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api_models import UserCreateIn, UserUpdateIn
from app.db import get_db
from app.db_models import User
from app.deps import client_ip, require_admin
from app.errors import AppError
from app.services import projects as svc
from app.services import users as user_svc

router = APIRouter(prefix="/api/admin", tags=["admin"])


def _user_row(user: User) -> dict:
    return {
        "id": user.id,
        "username": user.username,
        "full_name": user.full_name,
        "role": user.role,
        "is_active": user.is_active,
        "created_at": svc.iso(user.created_at),
        "last_login_at": svc.iso(user.last_login_at),
    }


@router.get("/users")
def list_users(admin: User = Depends(require_admin), db: Session = Depends(get_db)) -> list[dict]:
    users = db.scalars(select(User).order_by(User.id)).all()
    return [_user_row(u) for u in users]


@router.post("/users", status_code=201)
def create_user(
    body: UserCreateIn,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    user = user_svc.create_user(
        db,
        admin,
        username=body.username,
        full_name=body.full_name,
        password=body.password,
        role=body.role,
        ip=client_ip(request),
    )
    db.commit()
    return _user_row(user)


@router.patch("/users/{user_id}")
def update_user(
    user_id: int,
    body: UserUpdateIn,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    target = db.get(User, user_id)
    if target is None:
        raise AppError(404, "Không tìm thấy người dùng.")
    user_svc.update_user(
        db,
        admin,
        target,
        is_active=body.is_active,
        role=body.role,
        password=body.password,
        ip=client_ip(request),
    )
    db.commit()
    return _user_row(target)
