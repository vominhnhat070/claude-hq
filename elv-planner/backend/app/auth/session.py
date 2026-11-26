"""Phiên đăng nhập bằng cookie ký (itsdangerous), có thu hồi phía server, và cookie CSRF.

- Cookie phiên: HttpOnly, SameSite=Lax. Khi COOKIE_SECURE=true (HTTPS) tên là "__Host-elv_session"
  (có Secure, Path=/, không Domain). Khi chạy HTTP cục bộ tên là "elv_session".
- Nội dung token là {uid, sv}: sv là users.session_version tại thời điểm đăng nhập. Đăng xuất, đổi
  mật khẩu, khóa hoặc đổi vai trò sẽ tăng session_version, nên token cũ không còn hợp lệ dù cookie
  vẫn còn trong trình duyệt.
- csrf_token: KHÔNG HttpOnly để JavaScript đọc và gửi lại trong header X-CSRF-Token.
Mỗi request đều kiểm tra lại tài khoản còn hoạt động, session_version và vai trò trong CSDL.
"""

from __future__ import annotations

import secrets

from itsdangerous import BadData, URLSafeTimedSerializer
from sqlalchemy.orm import Session
from starlette.responses import Response

from app.db_models import User
from app.settings import get_settings

SESSION_COOKIE = "elv_session"  # tên khi chạy HTTP cục bộ
SESSION_COOKIE_HOST = "__Host-elv_session"  # tên khi COOKIE_SECURE=true
CSRF_COOKIE = "csrf_token"
CSRF_HEADER = "X-CSRF-Token"
_SALT = "elv-planner-session-v2"


def session_cookie_name() -> str:
    return SESSION_COOKIE_HOST if get_settings().cookie_secure else SESSION_COOKIE


def _serializer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(get_settings().secret_key, salt=_SALT)


def issue_session_token(user: User) -> str:
    return _serializer().dumps({"uid": user.id, "sv": int(user.session_version)})


def bump_session_version(user: User) -> None:
    """Vô hiệu hóa mọi token đã cấp cho người dùng. Người gọi chịu trách nhiệm commit."""
    user.session_version = int(user.session_version or 0) + 1


def load_session_user(db: Session, token: str) -> User | None:
    settings = get_settings()
    try:
        data = _serializer().loads(token, max_age=settings.session_hours * 3600)
    except BadData:
        return None
    if not isinstance(data, dict):
        return None
    user = db.get(User, data.get("uid"))
    if user is None or not user.is_active:
        return None
    version = data.get("sv")
    if not isinstance(version, int) or isinstance(version, bool):
        return None
    if version != user.session_version:
        return None
    return user


def new_csrf_token() -> str:
    return secrets.token_urlsafe(32)


def set_session_cookies(response: Response, user: User, csrf_token: str | None = None) -> None:
    settings = get_settings()
    response.set_cookie(
        session_cookie_name(),
        issue_session_token(user),
        max_age=settings.session_hours * 3600,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )
    set_csrf_cookie(response, csrf_token or new_csrf_token())


def set_csrf_cookie(response: Response, token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        CSRF_COOKIE,
        token,
        httponly=False,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )


def clear_session_cookies(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(
        session_cookie_name(),
        path="/",
        secure=settings.cookie_secure,
        httponly=True,
        samesite="lax",
    )
    if settings.cookie_secure:
        # Dọn cookie tên cũ (nếu trình duyệt còn giữ từ trước khi đổi tên).
        response.delete_cookie(SESSION_COOKIE, path="/")
    response.delete_cookie(CSRF_COOKIE, path="/")
