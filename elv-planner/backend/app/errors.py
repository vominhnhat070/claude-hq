"""Lỗi nghiệp vụ và bộ xử lý lỗi toàn cục. Mọi lỗi trả về dạng {"detail": "thông báo tiếng Việt"}."""

from __future__ import annotations

import logging
import re

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger("app.errors")


class AppError(Exception):
    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.message = message


STATUS_MESSAGES = {
    400: "Yêu cầu không hợp lệ.",
    401: "Vui lòng đăng nhập để tiếp tục.",
    403: "Bạn không có quyền thực hiện thao tác này.",
    404: "Không tìm thấy.",
    405: "Phương thức không được hỗ trợ.",
    409: "Dữ liệu bị trùng lặp.",
    413: "Tệp quá lớn.",
    422: "Dữ liệu không hợp lệ.",
    429: "Quá nhiều yêu cầu. Vui lòng thử lại sau.",
    500: "Hệ thống gặp lỗi. Vui lòng thử lại sau.",
}

_LOC_SKIP = {"body", "query", "path", "header", "cookie"}


def _describe_validation(exc: RequestValidationError) -> str:
    errors = exc.errors()
    if not errors:
        return STATUS_MESSAGES[422]
    loc = [str(part) for part in errors[0].get("loc", ()) if part not in _LOC_SKIP]
    field = ".".join(loc) or "(gốc)"
    return f"Dữ liệu không hợp lệ tại trường '{field}'."


def _json(status_code: int, message: str, headers: dict | None = None) -> JSONResponse:
    return JSONResponse({"detail": message}, status_code=status_code, headers=headers)


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(request: Request, exc: AppError) -> JSONResponse:  # noqa: ARG001
        return _json(exc.status_code, exc.message)

    @app.exception_handler(RateLimitExceeded)
    async def _rate_limited(request: Request, exc: RateLimitExceeded) -> JSONResponse:  # noqa: ARG001
        return _json(429, "Bạn gửi quá nhiều yêu cầu. Vui lòng thử lại sau ít phút.")

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, exc: RequestValidationError) -> JSONResponse:  # noqa: ARG001
        return _json(422, _describe_validation(exc))

    @app.exception_handler(StarletteHTTPException)
    async def _http(request: Request, exc: StarletteHTTPException) -> JSONResponse:  # noqa: ARG001
        message = STATUS_MESSAGES.get(exc.status_code, "Có lỗi xảy ra.")
        return _json(exc.status_code, message, headers=getattr(exc, "headers", None))

    @app.exception_handler(Exception)
    async def _unexpected(request: Request, exc: Exception) -> JSONResponse:  # noqa: ARG001
        logger.error(
            "Lỗi không mong muốn",
            extra={"event": "unhandled_error", "error_type": type(exc).__name__},
        )
        return _json(500, STATUS_MESSAGES[500])


_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def sanitize_request_id(value: str | None) -> str | None:
    if value and _REQUEST_ID_RE.match(value):
        return value
    return None
