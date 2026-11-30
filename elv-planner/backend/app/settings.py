"""Cấu hình ứng dụng, đọc từ biến môi trường và file .env (elv-planner/.env).

Khóa bí mật (SECRET_KEY) là bắt buộc trong MỌI môi trường, kể cả ENV=test (test tự sinh khóa ngẫu
nhiên trong conftest). Khóa API Claude và mật khẩu không bao giờ được ghi vào log.
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, ValidationError, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]  # thư mục elv-planner/
ENV_FILE = PROJECT_ROOT / ".env"
MIN_SECRET_LENGTH = 32
_LOCAL_HTTP_ORIGIN = re.compile(r"http://(localhost|127\.0\.0\.1)(:\d{1,5})?")


class ConfigError(RuntimeError):
    """Cấu hình sai. Thông báo bằng tiếng Việt, không chứa giá trị bí mật."""


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    env: Literal["production", "development", "test"] = "production"
    domain: str = "localhost"
    cookie_secure: bool = True
    cors_origins: str = ""
    secret_key: str = ""

    claude_api_key: str = ""
    claude_vision_model: str = "claude-opus-5-5"
    # Chế độ mô phỏng AI: bật khi ELV_MOCK_AI=1. Mặc định tự bật khi CLAUDE_API_KEY trống.
    elv_mock_ai: bool = False
    # Công cụ chuyển DWG: ODA File Converter (đường dẫn tệp thực thi) hoặc dwg2dxf trên PATH.
    oda_converter_path: str = ""
    # DWG tắt mặc định ở production (công cụ chuyển là phần mềm bên thứ ba, xử lý file không tin cậy).
    # Để trống: bật ở test/development, tắt ở production. Đặt true/false để ghi đè rõ ràng.
    dwg_conversion_enabled: bool | None = None
    dxf_max_entities: int = Field(default=200_000, ge=100, le=2_000_000)
    dxf_max_mb: int = Field(default=20, ge=1, le=200)
    image_max_pixels: int = Field(default=40_000_000, ge=1_000_000, le=200_000_000)
    worker_timeout_s: int = Field(default=60, ge=5, le=600)
    # Giới hạn bộ nhớ (MB) cho tiến trình xử lý file: RLIMIT_AS trên Linux, ProcessMemoryLimit trên Windows.
    worker_memory_mb: int = Field(default=768, ge=256, le=16384)
    converter_memory_mb: int = Field(default=768, ge=256, le=16384)
    # Số tiến trình xử lý file (worker, chuyển DWG) chạy đồng thời trên toàn máy chủ.
    worker_max_concurrent: int = Field(default=2, ge=1, le=32)
    # Số phân tích AI đồng thời trên toàn máy chủ. Mỗi người dùng chỉ có một phân tích AI tại một thời điểm.
    ai_max_concurrent: int = Field(default=4, ge=1, le=64)
    # Thời hạn cho cả một lần phân tích AI (mọi ô cộng lại), tính bằng giây.
    ai_request_deadline_s: int = Field(default=180, ge=30, le=900)
    # Phân tích DXF bằng Claude Code trên máy chạy ứng dụng (chế độ kết hợp, mặc định tắt). Dùng đăng nhập Claude Code
    # của chính người chạy ứng dụng, không cần CLAUDE_API_KEY. Chỉ nên bật khi mỗi người chạy ứng dụng trên máy mình.
    claude_code_enabled: bool = False
    claude_code_exe: str = ""  # trống thì tìm "claude" trong PATH
    claude_code_model: str = ""  # trống thì dùng model mặc định của Claude Code
    claude_code_timeout_s: int = Field(default=900, ge=60, le=3600)
    # Đọc tường AEC từ bản vẽ đang mở trong AutoCAD trên máy này (cần pywin32). Trống thì tắt.
    autocad_python: str = ""
    autocad_read_timeout_s: int = Field(default=120, ge=10, le=600)

    database_url: str = ""
    data_dir: str = "data"
    upload_max_mb: int = Field(default=25, ge=1, le=200)
    retention_days: int = Field(default=90, ge=1, le=3650)
    ai_calls_per_user_per_day: int = Field(default=50, ge=0)
    session_hours: int = Field(default=12, ge=1, le=168)
    api_json_max_kb: int = Field(default=2048, ge=1, le=10240)
    max_versions_per_project: int = Field(default=50, ge=1, le=1000)

    login_max_failures: int = Field(default=5, ge=1)
    login_window_minutes: int = Field(default=15, ge=1)
    account_lock_max_failures: int = Field(default=20, ge=1)
    account_lock_window_minutes: int = Field(default=60, ge=1)
    auth_provider: Literal["local"] = "local"

    rate_limit_enabled: bool = True
    rate_limit_default: str = "120/minute"
    rate_limit_login: str = "10/minute"

    @model_validator(mode="after")
    def _check_secret_key(self) -> "Settings":
        if not self.secret_key:
            raise ValueError(
                "Thiếu SECRET_KEY trong file .env. Tạo khóa bằng lệnh: "
                "python -c \"import secrets; print(secrets.token_urlsafe(48))\""
            )
        if len(self.secret_key) < MIN_SECRET_LENGTH:
            raise ValueError(
                f"SECRET_KEY quá ngắn, cần ít nhất {MIN_SECRET_LENGTH} ký tự."
            )
        return self

    @model_validator(mode="after")
    def _check_test_env(self) -> "Settings":
        if self.env == "test":
            if self.cookie_secure:
                raise ValueError(
                    "ENV=test chỉ dùng HTTP cục bộ: COOKIE_SECURE phải là false."
                )
            if self.domain != "localhost":
                raise ValueError("ENV=test chỉ dùng DOMAIN=localhost.")
        return self

    @model_validator(mode="after")
    def _check_cors_origins(self) -> "Settings":
        for raw in self.cors_origins.split(","):
            origin = raw.strip().rstrip("/")
            if not origin:
                continue
            if origin == "*":
                raise ValueError(
                    "CORS_ORIGINS không được chứa '*' vì API dùng cookie (allow_credentials)."
                )
            if origin.startswith("https://") and len(origin) > len("https://"):
                continue
            if self.env in ("development", "test") and _LOCAL_HTTP_ORIGIN.fullmatch(origin):
                continue
            raise ValueError(
                "CORS_ORIGINS chỉ chấp nhận https://... "
                "(http://localhost và http://127.0.0.1 chỉ dùng khi ENV=development hoặc test)."
            )
        return self

    @property
    def data_path(self) -> Path:
        path = Path(self.data_dir)
        return path if path.is_absolute() else PROJECT_ROOT / path

    @property
    def effective_database_url(self) -> str:
        if self.database_url:
            return self.database_url
        return f"sqlite:///{(self.data_path / 'elv_planner.db').as_posix()}"

    @property
    def scheme(self) -> str:
        return "https" if self.cookie_secure else "http"

    @property
    def allowed_origins(self) -> frozenset[str]:
        origins = {f"{self.scheme}://{self.domain}"}
        for raw in self.cors_origins.split(","):
            if raw.strip():
                origins.add(raw.strip().rstrip("/"))
        return frozenset(origins)

    @property
    def upload_max_bytes(self) -> int:
        return self.upload_max_mb * 1024 * 1024

    @property
    def api_json_max_bytes(self) -> int:
        return self.api_json_max_kb * 1024


def load_settings(**overrides) -> Settings:
    """Tạo Settings và đổi lỗi kiểm tra thành ConfigError tiếng Việt."""
    try:
        return Settings(**overrides)
    except ValidationError as exc:
        first = exc.errors()[0]
        message = str(first.get("msg", "")).removeprefix("Value error, ")
        raise ConfigError(message or "Cấu hình không hợp lệ.") from None


@lru_cache
def get_settings() -> Settings:
    return load_settings()
