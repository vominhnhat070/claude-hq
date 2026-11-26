"""Ghi nhật ký thao tác. Không ghi mật khẩu, token hay nội dung bản vẽ vào detail."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.db_models import Audit


def record(
    db: Session,
    action: str,
    entity_type: str,
    entity_id: object,
    user_id: int | None = None,
    detail: dict | None = None,
    ip: str | None = None,
) -> None:
    db.add(
        Audit(
            user_id=user_id,
            action=action,
            entity_type=entity_type,
            entity_id=str(entity_id),
            detail=detail,
            ip=ip,
        )
    )
