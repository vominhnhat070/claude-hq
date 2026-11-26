"""Interface xác thực. Hiện có LocalProvider; SSO/LDAP sẽ triển khai cùng interface này."""

from __future__ import annotations

from abc import ABC, abstractmethod

from sqlalchemy.orm import Session

from app.db_models import User


class AuthProvider(ABC):
    """Nguồn xác thực. Trả về User khi thông tin đúng và tài khoản đang hoạt động, ngược lại None.

    Không phân biệt "sai tài khoản" với "sai mật khẩu" ở đây để không lộ thông tin ra ngoài.
    """

    name: str

    @abstractmethod
    def authenticate(self, db: Session, username: str, password: str) -> User | None:
        raise NotImplementedError
