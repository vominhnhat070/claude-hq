"""Giới hạn tốc độ (slowapi).

Khóa đếm là IP của request. Khi chạy sau Caddy, uvicorn phải bật --proxy-headers và
--forwarded-allow-ips=<IP của Caddy> để IP thật được lấy từ X-Forwarded-For. Nếu không,
mọi người dùng sẽ có chung một IP (IP của proxy) và bị giới hạn chung.
"""

from __future__ import annotations

from slowapi import Limiter
from slowapi.util import get_remote_address

from app.settings import get_settings

_settings = get_settings()

limiter = Limiter(
    key_func=get_remote_address,
    default_limits=[_settings.rate_limit_default] if _settings.rate_limit_enabled else [],
    enabled=_settings.rate_limit_enabled,
    headers_enabled=False,
)

LOGIN_LIMIT = _settings.rate_limit_login
