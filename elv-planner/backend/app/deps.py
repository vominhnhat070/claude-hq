"""Dependency của FastAPI: người dùng hiện tại và quyền admin."""

from __future__ import annotations

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.auth.session import load_session_user, session_cookie_name
from app.db import get_db
from app.db_models import User
from app.errors import AppError


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = request.cookies.get(session_cookie_name())
    user = load_session_user(db, token) if token else None
    if user is None:
        raise AppError(401, "Vui lòng đăng nhập để tiếp tục.")
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "admin":
        raise AppError(403, "Chỉ quản trị viên mới được thực hiện thao tác này.")
    return user


def client_ip(request: Request) -> str:
    if request.client is None:
        return "unknown"
    return request.client.host[:45]
