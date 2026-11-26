"""Lớp xác thực. Chọn nhà cung cấp theo AUTH_PROVIDER (hiện chỉ có "local")."""

from __future__ import annotations

from app.auth.local import LocalProvider
from app.auth.provider import AuthProvider
from app.settings import get_settings


def get_provider() -> AuthProvider:
    provider = get_settings().auth_provider
    if provider == "local":
        return LocalProvider()
    raise RuntimeError(f"Nhà cung cấp xác thực chưa được hỗ trợ: {provider}")
