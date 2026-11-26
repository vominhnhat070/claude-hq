"""Đăng nhập, đăng xuất, thông tin người dùng hiện tại."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from app.api_models import LoginIn
from app.auth import get_provider
from app.auth import lockout
from app.auth.session import (
    bump_session_version,
    clear_session_cookies,
    load_session_user,
    session_cookie_name,
    set_session_cookies,
)
from app.db import get_db
from app.db_models import User
from app.deps import client_ip, get_current_user
from app.errors import AppError
from app.limiter import LOGIN_LIMIT, limiter
from app.services import ai_quota, audit

router = APIRouter(prefix="/api/auth", tags=["auth"])

INVALID_CREDENTIALS = "Tên đăng nhập hoặc mật khẩu không đúng."


def serialize_me(db: Session, user: User) -> dict:
    return {
        "id": user.id,
        "username": user.username,
        "full_name": user.full_name,
        "role": user.role,
        "ai_calls_remaining_today": ai_quota.remaining_today(db, user.id),
    }


@router.post("/login")
@limiter.limit(LOGIN_LIMIT)
def login(
    request: Request,
    response: Response,
    body: LoginIn,
    db: Session = Depends(get_db),
) -> dict:
    username = body.username.strip().lower()
    ip = client_ip(request)
    now = datetime.now(timezone.utc)

    locked = lockout.check_locked(db, username, ip, now)
    if locked is not None:
        # Không ghi thêm lượt thử khi đang khóa, để khóa tự hết sau cửa sổ thời gian.
        raise AppError(429, locked)

    user = get_provider().authenticate(db, username, body.password)
    if user is None:
        lockout.record(db, username, ip, success=False, reason=lockout.BAD_PASSWORD)
        db.commit()
        raise AppError(401, INVALID_CREDENTIALS)

    lockout.record(db, username, ip, success=True, reason=None)
    user.last_login_at = now
    audit.record(db, "auth.login", "user", user.id, user.id, None, ip)
    db.commit()
    set_session_cookies(response, user)
    return {"user": serialize_me(db, user)}


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)) -> dict:
    token = request.cookies.get(session_cookie_name())
    user = load_session_user(db, token) if token else None
    if user is not None:
        # Tăng session_version để token đã sao chép (kể cả trên thiết bị khác) không dùng được nữa.
        bump_session_version(user)
        db.commit()
    clear_session_cookies(response)
    return {"ok": True}


@router.get("/me")
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    return serialize_me(db, user)
