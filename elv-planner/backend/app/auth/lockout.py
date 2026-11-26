"""Khóa tạm sau nhiều lần đăng nhập sai. Có hai lớp, đều đếm lượt "bad_password" trong cửa sổ thời gian.

1. Theo cặp (tài khoản, IP): LOGIN_MAX_FAILURES lần sai trong LOGIN_WINDOW_MINUTES.
   Khóa theo cặp để một IP dùng chung trong văn phòng không khóa cả nhóm.
2. Theo tài khoản (mọi IP): ACCOUNT_LOCK_MAX_FAILURES lần sai trong ACCOUNT_LOCK_WINDOW_MINUTES.
   Không kèm IP nên kẻ tấn công đổi IP vẫn bị chặn. Đổi lại, người khác có thể cố tình thử sai để
   làm tài khoản thật bị khóa tạm (xem ASSUMPTIONS.md mục 2).

Đếm từ lần đăng nhập thành công gần nhất trong cùng phạm vi (nếu có). Lượt bị khóa không được ghi
thêm, nên khóa tự hết sau cửa sổ kể từ lần sai cuối cùng được tính.
Tên tài khoản không tồn tại cũng bị đếm, nên thông báo khóa không lộ tài khoản có thật hay không.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.db_models import LoginAttempt
from app.settings import get_settings

BAD_PASSWORD = "bad_password"


def pair_lock_message(minutes: int) -> str:
    return f"Đăng nhập thất bại quá nhiều lần. Vui lòng thử lại sau {minutes} phút."


def account_lock_message(minutes: int) -> str:
    return (
        "Tài khoản tạm khóa do đăng nhập sai quá nhiều lần. "
        f"Vui lòng thử lại sau {minutes} phút."
    )


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def _failures(
    db: Session, username: str, now: datetime, window_minutes: int, ip: str | None
) -> int:
    start = now - timedelta(minutes=window_minutes)
    scope = [LoginAttempt.username == username]
    if ip is not None:
        scope.append(LoginAttempt.ip == ip)

    last_success = db.scalar(
        select(func.max(LoginAttempt.created_at)).where(
            *scope, LoginAttempt.success.is_(True)
        )
    )
    if last_success is not None:
        start = max(start, _as_utc(last_success))

    return db.scalar(
        select(func.count(LoginAttempt.id)).where(
            *scope,
            LoginAttempt.success.is_(False),
            LoginAttempt.reason == BAD_PASSWORD,
            LoginAttempt.created_at >= start,
        )
    ) or 0


def check_locked(
    db: Session, username: str, ip: str, now: datetime | None = None
) -> str | None:
    """Trả về thông báo khóa (tiếng Việt) nếu đang bị khóa, ngược lại None."""
    settings = get_settings()
    now = now or datetime.now(timezone.utc)

    pair = _failures(db, username, now, settings.login_window_minutes, ip)
    if pair >= settings.login_max_failures:
        return pair_lock_message(settings.login_window_minutes)

    account = _failures(db, username, now, settings.account_lock_window_minutes, None)
    if account >= settings.account_lock_max_failures:
        return account_lock_message(settings.account_lock_window_minutes)
    return None


def record(db: Session, username: str, ip: str, success: bool, reason: str | None) -> None:
    db.add(LoginAttempt(username=username, ip=ip, success=success, reason=reason))
    db.flush()


def purge_old_login_attempts(db: Session, now: datetime | None = None) -> int:
    """Xóa lượt đăng nhập cũ hơn cửa sổ dài nhất. Các lượt này không còn ảnh hưởng tới khóa."""
    settings = get_settings()
    now = now or datetime.now(timezone.utc)
    window = max(settings.login_window_minutes, settings.account_lock_window_minutes)
    cutoff = now - timedelta(minutes=window)
    result = db.execute(delete(LoginAttempt).where(LoginAttempt.created_at < cutoff))
    return result.rowcount or 0
