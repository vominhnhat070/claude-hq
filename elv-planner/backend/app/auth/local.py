"""Xác thực bằng tài khoản nội bộ lưu trong bảng users."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.passwords import needs_rehash, hash_password, verify_dummy, verify_password
from app.auth.provider import AuthProvider
from app.db_models import User


class LocalProvider(AuthProvider):
    name = "local"

    def authenticate(self, db: Session, username: str, password: str) -> User | None:
        user = db.scalar(select(User).where(User.username == username))
        if user is None:
            verify_dummy(password)
            return None
        if not verify_password(user.password_hash, password):
            return None
        if not user.is_active:
            return None
        if needs_rehash(user.password_hash):
            user.password_hash = hash_password(password)
        return user
