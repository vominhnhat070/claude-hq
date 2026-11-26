"""Kiểm tra sức khỏe. Không cần đăng nhập. Dùng cho healthcheck của Docker và giám sát."""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app import APP_VERSION
from app.db import get_sessionmaker

router = APIRouter(tags=["health"])


@router.get("/api/health")
def health() -> JSONResponse:
    try:
        with get_sessionmaker()() as db:
            db.execute(text("SELECT 1"))
        db_status = "ok"
    except Exception:  # noqa: BLE001
        db_status = "error"
    ok = db_status == "ok"
    body = {"status": "ok" if ok else "degraded", "db": db_status, "version": APP_VERSION}
    return JSONResponse(body, status_code=200 if ok else 503)
