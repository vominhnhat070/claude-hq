"""Middleware: header bảo mật, kiểm tra CSRF double-submit và Origin, log request dạng JSON."""

from __future__ import annotations

import logging
import secrets
import time
import uuid

from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from app.auth.session import CSRF_COOKIE, CSRF_HEADER, new_csrf_token, set_csrf_cookie
from app.errors import sanitize_request_id
from app.settings import get_settings

logger = logging.getLogger("app.http")

UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
LOGIN_PATH = "/api/auth/login"
CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob:; font-src 'self' data:; connect-src 'self'; "
    "object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
)
SECURITY_HEADERS = {
    "Content-Security-Policy": CSP,
    "X-Frame-Options": "DENY",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Cross-Origin-Opener-Policy": "same-origin",
}


def check_csrf(request: Request) -> str | None:
    """Trả về thông báo lỗi tiếng Việt nếu yêu cầu không hợp lệ, ngược lại None."""
    settings = get_settings()
    origin = request.headers.get("origin")
    if origin is not None and origin.rstrip("/") not in settings.allowed_origins:
        return "Yêu cầu bị từ chối vì nguồn không được phép."
    if request.url.path == LOGIN_PATH:
        # Đăng nhập không có token CSRF, nhưng bắt buộc phải có Origin hợp lệ.
        if origin is None:
            return "Yêu cầu bị từ chối vì thiếu thông tin nguồn."
        return None
    cookie_token = request.cookies.get(CSRF_COOKIE)
    header_token = request.headers.get(CSRF_HEADER)
    if not cookie_token or not header_token or not secrets.compare_digest(cookie_token, header_token):
        return "Phiên làm việc không hợp lệ. Hãy tải lại trang và thử lại."
    return None


class SecurityMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        settings = get_settings()
        request_id = sanitize_request_id(request.headers.get("x-request-id")) or uuid.uuid4().hex
        started = time.perf_counter()
        is_api = request.url.path.startswith("/api/")

        failure = check_csrf(request) if is_api and request.method in UNSAFE_METHODS else None
        if failure is not None:
            response: Response = JSONResponse({"detail": failure}, status_code=403)
        else:
            response = await call_next(request)

        for name, value in SECURITY_HEADERS.items():
            response.headers.setdefault(name, value)
        if settings.cookie_secure:
            response.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
        if is_api:
            # setdefault: route có chủ định (ví dụ xem trước ảnh: private, max-age) giữ nguyên header của nó.
            response.headers.setdefault("Cache-Control", "no-store")
            if CSRF_COOKIE not in request.cookies:
                set_csrf_cookie(response, new_csrf_token())
        response.headers["X-Request-ID"] = request_id

        logger.info(
            "http_request",
            extra={
                "event": "http_request",
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status": response.status_code,
                "duration_ms": round((time.perf_counter() - started) * 1000, 1),
            },
        )
        return response
