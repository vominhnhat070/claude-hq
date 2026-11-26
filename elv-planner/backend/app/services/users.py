"""Nghiệp vụ quản lý người dùng (chỉ admin gọi). Quy tắc tên đăng nhập dùng chung với create_admin."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth.passwords import hash_password, password_policy_error
from app.auth.session import bump_session_version
from app.db_models import User
from app.errors import AppError
from app.services import audit

USERNAME_MIN = 3
USERNAME_MAX = 64
_USERNAME_CHARS = set("abcdefghijklmnopqrstuvwxyz0123456789._-")
USERNAME_RULE_MESSAGE = (
    "Tên đăng nhập cần 3 đến 64 ký tự, chỉ gồm chữ không dấu, số, dấu chấm, gạch dưới hoặc gạch ngang."
)


def clean_username(username: str) -> str:
    """Chuẩn hóa và kiểm tra tên đăng nhập. Ném AppError (422) nếu không hợp lệ."""
    cleaned = username.strip().lower()
    if not USERNAME_MIN <= len(cleaned) <= USERNAME_MAX or not set(cleaned) <= _USERNAME_CHARS:
        raise AppError(422, USERNAME_RULE_MESSAGE)
    return cleaned


def _check_password(password: str) -> None:
    message = password_policy_error(password)
    if message:
        raise AppError(422, message)


def create_user(
    db: Session,
    admin: User,
    username: str,
    full_name: str,
    password: str,
    role: str,
    ip: str | None,
) -> User:
    cleaned = clean_username(username)
    name = full_name.strip()
    if not name:
        raise AppError(422, "Họ và tên không được để trống.")
    _check_password(password)
    exists = db.scalar(select(func.count(User.id)).where(User.username == cleaned))
    if exists:
        raise AppError(409, "Tên đăng nhập đã tồn tại.")
    user = User(
        username=cleaned,
        full_name=name[:120],
        password_hash=hash_password(password),
        role=role,
        is_active=True,
    )
    db.add(user)
    db.flush()
    audit.record(db, "user.create", "user", user.id, admin.id, {"role": role}, ip)
    return user


def update_user(
    db: Session,
    admin: User,
    target: User,
    is_active: bool | None,
    role: str | None,
    password: str | None,
    ip: str | None,
) -> User:
    changes: dict[str, object] = {}
    if target.id == admin.id and (is_active is False or (role is not None and role != "admin")):
        raise AppError(400, "Không thể tự khóa hoặc hạ quyền chính tài khoản của mình.")
    revoke = False
    if is_active is not None and is_active != target.is_active:
        target.is_active = is_active
        changes["is_active"] = is_active
        revoke = True
    if role is not None and role != target.role:
        target.role = role
        changes["role"] = role
        revoke = True
    if password is not None:
        _check_password(password)
        target.password_hash = hash_password(password)
        changes["password"] = "đã đổi"  # chỉ ghi nhận việc đổi, không ghi giá trị
        revoke = True
    if revoke:
        # Mọi token đã cấp cho người dùng này không còn hợp lệ.
        bump_session_version(target)
    if changes:
        audit.record(db, "user.update", "user", target.id, admin.id, changes, ip)
    db.flush()
    return target
