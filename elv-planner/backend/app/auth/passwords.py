"""Băm mật khẩu bằng Argon2id. Không bao giờ lưu mật khẩu gốc."""

from __future__ import annotations

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.settings import get_settings

MIN_PASSWORD_LENGTH = 10
MAX_PASSWORD_LENGTH = 256


def _make_hasher() -> PasswordHasher:
    # Production dùng tham số mặc định của argon2-cffi (Argon2id). ENV=test dùng tham số
    # nhẹ để bộ kiểm thử chạy nhanh. Không bao giờ dùng tham số nhẹ ngoài môi trường test.
    if get_settings().env == "test":
        return PasswordHasher(time_cost=1, memory_cost=8192, parallelism=1)
    return PasswordHasher()


_hasher = _make_hasher()
# Băm giả để so sánh khi tài khoản không tồn tại: thời gian phản hồi giống nhau.
_DUMMY_HASH = _hasher.hash("khong-co-mat-khau-that-chi-de-can-thoi-gian")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def verify_dummy(password: str) -> None:
    """Tốn đúng lượng công việc như khi kiểm tra mật khẩu thật, rồi bỏ kết quả."""
    verify_password(_DUMMY_HASH, password)


def needs_rehash(password_hash: str) -> bool:
    return _hasher.check_needs_rehash(password_hash)


def password_policy_error(password: str) -> str | None:
    if len(password) < MIN_PASSWORD_LENGTH:
        return f"Mật khẩu phải có ít nhất {MIN_PASSWORD_LENGTH} ký tự."
    if len(password) > MAX_PASSWORD_LENGTH:
        return f"Mật khẩu không được quá {MAX_PASSWORD_LENGTH} ký tự."
    if not password.strip():
        return "Mật khẩu không được chỉ gồm khoảng trắng."
    return None
