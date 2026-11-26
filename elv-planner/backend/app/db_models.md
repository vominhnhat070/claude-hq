# Mô hình cơ sở dữ liệu ELV Planner (SQLAlchemy 2.0)

Tài liệu này mô tả các bảng cho backend FastAPI. Mặc định dùng SQLite. Khi đặt `DATABASE_URL` sang PostgreSQL thì cùng mã model chạy được. Chi tiết dữ liệu mặt bằng, thiết kế và quy tắc nằm ở `schemas/` và `config/rules.json`, xem thêm `elv-planner/DATA.md`.

## 1. Chọn cơ sở dữ liệu

| Cấu hình | `DATABASE_URL` mẫu | Khi nào dùng |
|---|---|---|
| SQLite (mặc định) | `sqlite:///./data/elv_planner.db` | Ứng dụng nội bộ, một máy chủ, ít người dùng đồng thời. Không cần cài thêm dịch vụ. |
| PostgreSQL | `postgresql+psycopg://elv:***@db-host:5432/elv_planner` | Nhiều người sửa cùng lúc, cần chạy nhiều tiến trình, cần sao lưu và giám sát chuyên nghiệp. |

Quy ước để cùng một mã chạy được trên cả hai:

- Khóa chính dùng `BigInteger`, nhưng trên SQLite phải dùng `Integer` để có tự tăng: `BigInteger().with_variant(Integer, "sqlite")`.
- Cột JSON dùng `JSON().with_variant(JSONB(), "postgresql")`.
- Trạng thái và vai trò dùng `String` kèm `CheckConstraint`, không dùng `Enum` gốc của PostgreSQL. Cách này dễ đổi giữa hai CSDL và dễ migrate hơn.
- Thời gian dùng `DateTime(timezone=True)` với `server_default=func.now()`.
- Với SQLite, bật khóa ngoại và WAL khi mở kết nối:

```python
from sqlalchemy import event
from sqlalchemy.engine import Engine

@event.listens_for(Engine, "connect")
def _sqlite_pragmas(dbapi_conn, _):
    if type(dbapi_conn).__module__.startswith("sqlite3"):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.execute("PRAGMA journal_mode=WAL")
        cur.close()
```

- Migration dùng Alembic. Với SQLite, khai báo `render_as_batch=True` trong `env.py` để `ALTER` hoạt động.
- PostgreSQL không tự đánh chỉ mục cho cột khóa ngoại, nên mọi cột `*_id` trong bảng này đều có index khai báo tường minh.

## 2. Sơ đồ quan hệ

```
users 1---* projects 1---* project_versions
  |            |  (current_version_id -> project_versions.id)
  |            |
  |            +---* project_versions.created_by -> users
  |
  +---* ai_usage (user_id, project_id tùy chọn)
  +---* audit (user_id tùy chọn)
login_attempts: không khóa ngoại tới users (email có thể không tồn tại)
```

## 3. Mã model

```python
# backend/app/db_models.py (mẫu tham chiếu, chưa phải file chạy)
from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger, Boolean, CheckConstraint, DateTime, ForeignKey, Index,
    Integer, JSON, Numeric, String, Text, UniqueConstraint, func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

# Khóa chính tự tăng dùng được trên cả SQLite lẫn PostgreSQL.
PK = BigInteger().with_variant(Integer, "sqlite")
JSON_T = JSON().with_variant(JSONB(), "postgresql")


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role IN ('user','admin')", name="ck_users_role"),
    )

    id: Mapped[int] = mapped_column(PK, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)          # lưu chữ thường
    password_hash: Mapped[str] = mapped_column(String(255))               # argon2/bcrypt, không lưu mật khẩu gốc
    display_name: Mapped[str] = mapped_column(String(120))
    role: Mapped[str] = mapped_column(String(16), default="user", server_default="user")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    projects: Mapped[list["Project"]] = relationship(back_populates="owner", foreign_keys="Project.owner_id")


class Project(Base):
    __tablename__ = "projects"
    __table_args__ = (
        CheckConstraint("status IN ('draft','active','archived')", name="ck_projects_status"),
        Index("ix_projects_owner_id", "owner_id"),
        Index("ix_projects_current_version_id", "current_version_id"),
    )

    id: Mapped[int] = mapped_column(PK, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="draft", server_default="draft")
    # Tham chiếu vòng tới project_versions: tạo sau khi bảng versions có mặt (use_alter trong migration).
    current_version_id: Mapped[int | None] = mapped_column(
        ForeignKey("project_versions.id", ondelete="SET NULL", use_alter=True, name="fk_projects_current_version"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)  # xóa mềm

    owner: Mapped[User] = relationship(back_populates="projects", foreign_keys=[owner_id])
    versions: Mapped[list["ProjectVersion"]] = relationship(
        back_populates="project", foreign_keys="ProjectVersion.project_id", cascade="all, delete-orphan"
    )


class ProjectVersion(Base):
    __tablename__ = "project_versions"
    __table_args__ = (
        UniqueConstraint("project_id", "version_no", name="uq_versions_project_no"),
        Index("ix_project_versions_project_id", "project_id"),
        Index("ix_project_versions_created_by", "created_by"),
    )

    id: Mapped[int] = mapped_column(PK, primary_key=True, autoincrement=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    version_no: Mapped[int] = mapped_column(Integer)
    plan_json: Mapped[dict] = mapped_column(JSON_T)        # khớp plan.schema.json
    design_json: Mapped[dict | None] = mapped_column(JSON_T, nullable=True)  # khớp design.schema.json
    rules_version: Mapped[str] = mapped_column(String(20))  # ví dụ "1.0.0", lấy từ rules.json
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    project: Mapped[Project] = relationship(back_populates="versions", foreign_keys=[project_id])


class AiUsage(Base):
    __tablename__ = "ai_usage"
    __table_args__ = (
        Index("ix_ai_usage_user_created", "user_id", "created_at"),
        Index("ix_ai_usage_project_id", "project_id"),
    )

    id: Mapped[int] = mapped_column(PK, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    project_id: Mapped[int | None] = mapped_column(ForeignKey("projects.id", ondelete="SET NULL"), nullable=True)
    provider: Mapped[str] = mapped_column(String(40))       # ví dụ "anthropic", "local"
    model: Mapped[str] = mapped_column(String(80))
    purpose: Mapped[str] = mapped_column(String(40))        # "extract_plan", "suggest_design", "chat"
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[Decimal] = mapped_column(Numeric(10, 6), default=Decimal("0"))
    request_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class LoginAttempt(Base):
    __tablename__ = "login_attempts"
    __table_args__ = (
        Index("ix_login_attempts_email_created", "email", "created_at"),
        Index("ix_login_attempts_ip_created", "ip", "created_at"),
    )

    id: Mapped[int] = mapped_column(PK, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(254))         # lưu chữ thường, kể cả email không tồn tại
    ip: Mapped[str] = mapped_column(String(45))             # đủ cho IPv6
    success: Mapped[bool] = mapped_column(Boolean)
    reason: Mapped[str | None] = mapped_column(String(40), nullable=True)  # "bad_password", "locked", ...
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Audit(Base):
    __tablename__ = "audit"
    __table_args__ = (
        Index("ix_audit_entity", "entity_type", "entity_id"),
        Index("ix_audit_user_created", "user_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(PK, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    action: Mapped[str] = mapped_column(String(60))         # "project.create", "version.publish", ...
    entity_type: Mapped[str] = mapped_column(String(40))
    entity_id: Mapped[str] = mapped_column(String(64))
    detail: Mapped[dict | None] = mapped_column(JSON_T, nullable=True)  # không chứa mật khẩu hay token
    ip: Mapped[str | None] = mapped_column(String(45), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
```

## 4. Ghi chú vận hành

- Mật khẩu chỉ lưu dưới dạng băm (`password_hash`). Không ghi mật khẩu hay token vào `audit.detail`, `login_attempts` hay log.
- `login_attempts` dùng để khóa tạm thời sau nhiều lần sai. Ví dụ: đếm bản ghi `success = false` theo `email` và `ip` trong 15 phút gần nhất. Ngưỡng cụ thể là giả định, cần thống nhất với đội bảo mật.
- `ai_usage` dùng để kiểm soát chi phí theo người dùng và theo dự án. Mỗi lần gọi mô hình AI ghi một dòng, kể cả khi lỗi (token = 0).
- `project_versions` là bản lưu bất biến. Mỗi lần lưu tạo một dòng mới với `version_no` tăng dần. Không sửa dòng cũ. `projects.current_version_id` trỏ tới bản đang dùng.
- Xóa dự án là xóa mềm (`deleted_at`). Muốn xóa hẳn thì xóa `projects` và các phiên bản đi kèm theo `CASCADE`.
- Nếu dùng PostgreSQL và số dòng `audit` và `ai_usage` lớn, có thể phân vùng theo tháng. Chưa cần cho giai đoạn đầu.
- Truy vấn kiểm tra FK chưa có chỉ mục trên PostgreSQL: xem mục "Find unindexed foreign keys" trong skill `ecc:postgres-patterns`.
