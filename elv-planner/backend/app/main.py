"""Điểm vào FastAPI: python -m uvicorn app.main:app (chạy trong thư mục backend)."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from fastapi.staticfiles import StaticFiles
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import Scope

from app import APP_VERSION
from app.errors import install_error_handlers
from app.limiter import limiter
from app.body_limit import BodyLimitMiddleware
from app.logging_setup import configure_logging
from app.migrate import run_migrations
from app.routers import admin, analysis, auth, cabling, export, health, projects, proposal
from app.security import SecurityMiddleware
from app.services.maintenance import maintenance_loop
from app.settings import PROJECT_ROOT, get_settings

logger = logging.getLogger("app.main")
FRONTEND_DIST = PROJECT_ROOT / "frontend" / "dist"


class SPAStaticFiles(StaticFiles):
    """Phục vụ frontend đã build. Đường dẫn không có tệp thì trả index.html (cho router phía client).

    Đường dẫn /api/... không bao giờ rơi vào fallback này.
    """

    async def get_response(self, path: str, scope: Scope):
        # os.path.normpath trên Windows đổi '/' thành '\', nên chuẩn hóa trước khi so sánh.
        normalized = path.replace("\\", "/")
        if normalized == "api" or normalized.startswith("api/"):
            raise StarletteHTTPException(status_code=404)
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as exc:
            last = normalized.rsplit("/", 1)[-1]
            if exc.status_code != 404 or "." in last:
                raise
            return await super().get_response("index.html", scope)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    logger.info("Khởi động ứng dụng", extra={"event": "startup"})
    await asyncio.to_thread(run_migrations)
    task = asyncio.create_task(maintenance_loop())
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
        logger.info("Dừng ứng dụng", extra={"event": "shutdown"})


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging()
    app = FastAPI(
        title="ELV Planner",
        version=APP_VERSION,
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None if settings.env == "production" else "/api/openapi.json",
    )
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    install_error_handlers(app)

    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(projects.router)
    app.include_router(admin.router)
    app.include_router(analysis.router)
    app.include_router(proposal.router)
    app.include_router(cabling.router)
    app.include_router(export.router)

    # Thứ tự (add_middleware bọc từ trong ra ngoài, middleware thêm sau nằm ngoài cùng):
    # giới hạn body -> CORS -> bảo mật -> giới hạn tốc độ -> ứng dụng.
    app.add_middleware(SlowAPIMiddleware)
    app.add_middleware(SecurityMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=sorted(settings.allowed_origins),
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-CSRF-Token"],
    )
    app.add_middleware(BodyLimitMiddleware)

    if (FRONTEND_DIST / "index.html").is_file():
        app.mount("/", SPAStaticFiles(directory=FRONTEND_DIST, html=True), name="frontend")
    else:

        @app.get("/", include_in_schema=False)
        def frontend_missing() -> PlainTextResponse:
            return PlainTextResponse(
                "Giao diện chưa được build. Chạy 'npm run build' trong thư mục frontend.",
                status_code=503,
            )

    return app


app = create_app()
