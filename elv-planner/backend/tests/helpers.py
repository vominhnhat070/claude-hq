"""Hàm phụ trợ cho kiểm thử: tạo người dùng, đăng nhập, dữ liệu mẫu hợp lệ."""

from __future__ import annotations

import copy
import json
from pathlib import Path

from app.auth.passwords import hash_password
from app.db import get_sessionmaker
from app.db_models import User

ROOT = Path(__file__).resolve().parents[2]  # elv-planner/
SAMPLES = ROOT / "samples"
TEST_IP = "testclient"  # IP mà TestClient gán cho request
PASSWORD = "Mat-khau-kiem-thu-2026"  # chỉ dùng trong pytest, không phải mật khẩu thật

FORM_INPUTS = {
    "building_type": {"value": "nha_o", "assumed": False},
    "security_level": {"value": "trung_binh", "assumed": True},
    "outdoor_observe_areas": {"value": [], "assumed": True},
    "wifi_users": {"value": 20, "assumed": True},
    "ceiling_height_mm": {"value": 3000, "assumed": True},
    "rack_location": {"value": None, "assumed": True},
    "retention_days": {"value": 30, "assumed": True},
}


def load_sample_plan(name: str = "nha-o-1-tang.plan.json") -> dict:
    return json.loads((SAMPLES / name).read_text(encoding="utf-8"))


def minimal_design(plan_ref: str = "P1") -> dict:
    return {
        "schema_version": "1.0",
        "plan_ref": plan_ref,
        "form_inputs": copy.deepcopy(FORM_INPUTS),
        "devices": [],
        "cable_runs": [],
        "bins": [],
    }


def make_user(
    username: str,
    role: str = "user",
    password: str = PASSWORD,
    full_name: str | None = None,
    is_active: bool = True,
) -> int:
    with get_sessionmaker()() as db:
        user = User(
            username=username,
            full_name=full_name or username,
            password_hash=hash_password(password),
            role=role,
            is_active=is_active,
        )
        db.add(user)
        db.commit()
        return user.id


def login(client, username: str, password: str = PASSWORD):
    return client.post("/api/auth/login", json={"username": username, "password": password})


def login_as(client, username: str, role: str = "user") -> int:
    """Tạo người dùng rồi đăng nhập. Trả về id người dùng."""
    user_id = make_user(username, role=role)
    response = login(client, username)
    assert response.status_code == 200, response.text
    return user_id


def csrf(client) -> dict:
    return {"X-CSRF-Token": client.cookies.get("csrf_token", "")}
