"""Hạn mức lượt gọi AI theo người dùng mỗi ngày (UTC), chống race, có hoàn lượt.

Cơ chế: bảng ai_quota_daily giữ bộ đếm (user_id, day, used). Mỗi lần phân tích:
1. Tạo dòng đếm của hôm nay nếu chưa có (INSERT ... ON CONFLICT DO NOTHING).
2. UPDATE used = used + units WHERE used + units <= LIMIT. Điều kiện nằm trong cùng câu lệnh ghi, nên hai
   yêu cầu đồng thời không thể cùng vượt hạn mức (SQLite serialize ghi, PostgreSQL khóa dòng khi UPDATE).
3. Ghi một dòng ai_usage (units = số lượt đã trừ) để lưu vết chi phí. Người gọi chịu trách nhiệm commit.
4. Lỗi do upstream: refund() trả lại lượt chưa dùng và giảm units trên dòng ai_usage tương ứng.
"""

from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.orm import Session

from app.db_models import AiQuotaDaily, AiUsage
from app.errors import AppError
from app.settings import get_settings

QUOTA_MESSAGE = "Bạn đã dùng hết số lượt AI trong hôm nay. Thử lại vào ngày mai."


def today() -> date:
    return datetime.now(timezone.utc).date()


def _ensure_counter(db: Session, user_id: int, day: date) -> None:
    values = {"user_id": user_id, "day": day, "used": 0}
    if db.get_bind().dialect.name == "postgresql":
        stmt = postgresql.insert(AiQuotaDaily).values(**values)
    else:
        stmt = sqlite.insert(AiQuotaDaily).values(**values)
    db.execute(stmt.on_conflict_do_nothing(index_elements=["user_id", "day"]))


def remaining_today(db: Session, user_id: int) -> int:
    used = db.scalar(
        select(AiQuotaDaily.used).where(
            AiQuotaDaily.user_id == user_id, AiQuotaDaily.day == today()
        )
    ) or 0
    return max(0, get_settings().ai_calls_per_user_per_day - used)


def consume(
    db: Session,
    user_id: int,
    project_id: int | None,
    purpose: str,
    provider: str = "anthropic",
    model: str | None = None,
    units: int = 1,
) -> AiUsage:
    """Trừ `units` lượt của hôm nay. Thiếu lượt thì ném AppError 429 và không trừ gì cả."""
    if units < 1:
        raise ValueError("units phải lớn hơn 0")
    limit = get_settings().ai_calls_per_user_per_day
    day = today()
    _ensure_counter(db, user_id, day)
    result = db.execute(
        update(AiQuotaDaily)
        .where(
            AiQuotaDaily.user_id == user_id,
            AiQuotaDaily.day == day,
            AiQuotaDaily.used + units <= limit,
        )
        .values(used=AiQuotaDaily.used + units)
    )
    if (result.rowcount or 0) != 1:
        raise AppError(429, QUOTA_MESSAGE)

    row = AiUsage(
        user_id=user_id,
        project_id=project_id,
        provider=provider,
        model=model or get_settings().claude_vision_model,
        purpose=purpose,
        units=units,
    )
    db.add(row)
    db.flush()
    return row


def refund(db: Session, usage: AiUsage, units: int, day: date | None = None) -> int:
    """Hoàn tối đa `units` lượt đã trừ cho lần gọi `usage`. Trả về số lượt đã hoàn.

    Không hoàn quá số lượt đã trừ trên dòng usage. `day` là ngày lúc trừ (mặc định hôm nay UTC).
    Người gọi chịu trách nhiệm commit.
    """
    amount = min(max(0, int(units)), int(usage.units or 0))
    if amount == 0:
        return 0
    result = db.execute(
        update(AiQuotaDaily)
        .where(
            AiQuotaDaily.user_id == usage.user_id,
            AiQuotaDaily.day == (day or today()),
            AiQuotaDaily.used >= amount,
        )
        .values(used=AiQuotaDaily.used - amount)
    )
    if (result.rowcount or 0) != 1:
        return 0
    usage.units = usage.units - amount
    db.flush()
    return amount
