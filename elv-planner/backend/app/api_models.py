"""Mô hình dữ liệu đầu vào của API (Pydantic). Từ chối trường lạ để tránh ghi nhầm."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LoginIn(_Strict):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class ProjectCreateIn(_Strict):
    name: str = Field(min_length=1, max_length=200)
    building_type: Literal["nha_o", "nha_pho", "showroom", "van_phong", "kho_xuong", "khac"] | None = None


class AnalysisPatchIn(_Strict):
    """Chỉ hai thao tác: xác nhận cảnh báo (theo id w1, w2, ...) và sửa tỉ lệ mm/px khi hiệu chỉnh."""

    confirmed_ids: list[str] | None = Field(default=None, max_length=500)
    mm_per_px: float | None = Field(default=None, gt=0, le=1000)


class ProjectUpdateIn(_Strict):
    name: str | None = Field(default=None, max_length=200)
    plan: dict | None = None
    design: dict | None = None
    form_inputs: dict | None = None
    analysis: AnalysisPatchIn | None = None


class UserCreateIn(_Strict):
    username: str = Field(min_length=3, max_length=64)
    full_name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=1, max_length=256)
    role: Literal["admin", "user"] = "user"


class UserUpdateIn(_Strict):
    is_active: bool | None = None
    role: Literal["admin", "user"] | None = None
    password: str | None = Field(default=None, max_length=256)
