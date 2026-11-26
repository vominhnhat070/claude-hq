"""Giới hạn số phân tích AI chạy đồng thời: tối đa một lần cho mỗi người, và AI_MAX_CONCURRENT trên toàn máy chủ.

Không chờ: người dùng đã có một phân tích đang chạy, hoặc máy chủ đã đủ số phân tích, thì trả 429 ngay (sau
tối đa 2 giây chờ chỗ toàn cục). Giữ chỗ bằng context manager để luôn được trả lại kể cả khi lỗi.
"""

from __future__ import annotations

import threading
from collections.abc import Iterator
from contextlib import contextmanager

from app.errors import AppError
from app.settings import get_settings

BUSY_PER_USER = "Bạn đang có một phân tích AI chạy. Chờ phân tích đó xong rồi thử lại."
BUSY_GLOBAL = "Máy chủ đang phân tích nhiều bản vẽ bằng AI. Thử lại sau ít phút."
GLOBAL_WAIT_S = 2.0

_lock = threading.Lock()
_active_users: set[int] = set()
_global: threading.BoundedSemaphore | None = None


def _global_semaphore() -> threading.BoundedSemaphore:
    global _global
    with _lock:
        if _global is None:
            _global = threading.BoundedSemaphore(get_settings().ai_max_concurrent)
        return _global


def reset_for_tests() -> None:
    """Xóa trạng thái giữ chỗ và đọc lại cấu hình. Chỉ dùng trong kiểm thử."""
    global _global
    with _lock:
        _active_users.clear()
        _global = None


@contextmanager
def ai_slot(user_id: int) -> Iterator[None]:
    with _lock:
        if user_id in _active_users:
            raise AppError(429, BUSY_PER_USER)
        _active_users.add(user_id)
    try:
        semaphore = _global_semaphore()
        if not semaphore.acquire(timeout=GLOBAL_WAIT_S):
            raise AppError(429, BUSY_GLOBAL)
        try:
            yield
        finally:
            semaphore.release()
    finally:
        with _lock:
            _active_users.discard(user_id)
