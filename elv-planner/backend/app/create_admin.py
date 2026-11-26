"""Tạo tài khoản quản trị đầu tiên: python -m app.create_admin

Không có mật khẩu mặc định. Lệnh hỏi mật khẩu bằng getpass (không hiển thị). Với CI, đặt biến
môi trường ELV_ADMIN_PASSWORD (không ghi mật khẩu vào lệnh hoặc file).
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from getpass import getpass

from sqlalchemy import func, select

from app.auth.passwords import hash_password, password_policy_error
from app.db import get_sessionmaker
from app.db_models import User
from app.errors import AppError
from app.migrate import run_migrations
from app.services import audit
from app.services.users import clean_username

logger = logging.getLogger("app.create_admin")


def _read_password() -> str:
    env_value = os.environ.get("ELV_ADMIN_PASSWORD")
    if env_value:
        return env_value
    first = getpass("Mật khẩu quản trị (tối thiểu 10 ký tự): ")
    second = getpass("Nhập lại mật khẩu: ")
    if first != second:
        raise ValueError("Hai mật khẩu không khớp.")
    return first


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Tạo tài khoản quản trị viên đầu tiên.")
    parser.add_argument("--username", help="Tên đăng nhập (mặc định: admin)")
    parser.add_argument("--full-name", default="Quản trị viên", help="Họ và tên hiển thị")
    args = parser.parse_args(argv)

    try:
        raw_username = args.username or input("Tên đăng nhập quản trị (Enter để dùng 'admin'): ")
    except EOFError:
        raw_username = ""
    try:
        username = clean_username(raw_username or "admin")
    except AppError as exc:
        print(f"Không tạo được tài khoản: {exc.message}", file=sys.stderr)
        return 1

    try:
        password = _read_password()
    except (EOFError, KeyboardInterrupt, ValueError) as exc:
        print(f"Không tạo được tài khoản: {exc or 'thiếu mật khẩu.'}", file=sys.stderr)
        return 1

    problem = password_policy_error(password)
    if problem:
        print(f"Không tạo được tài khoản: {problem}", file=sys.stderr)
        return 1

    run_migrations()
    with get_sessionmaker()() as db:
        exists = db.scalar(select(func.count(User.id)).where(User.username == username))
        if exists:
            print("Không tạo được tài khoản: tên đăng nhập đã tồn tại.", file=sys.stderr)
            return 1
        user = User(
            username=username,
            full_name=args.full_name.strip()[:120] or "Quản trị viên",
            password_hash=hash_password(password),
            role="admin",
            is_active=True,
        )
        db.add(user)
        db.flush()
        audit.record(db, "user.create_admin", "user", user.id, user.id, {"role": "admin"})
        db.commit()
    print(f"Đã tạo tài khoản quản trị '{username}'.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
