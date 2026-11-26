"""Giới hạn số phiên bản giữ lại mỗi dự án: xóa bản cũ nhất, không xóa bản hiện tại."""

from __future__ import annotations

import app.services.projects as projects_svc
from app.settings import get_settings
from tests.helpers import csrf, load_sample_plan, login_as


def _versions(client, project_id: int) -> list[dict]:
    return client.get(f"/api/projects/{project_id}/versions").json()


def _new_version(client, project_id: int, label: str) -> None:
    plan = load_sample_plan()
    plan["floors"][0]["name"] = label
    response = client.put(
        f"/api/projects/{project_id}", json={"plan": plan}, headers=csrf(client)
    )
    assert response.status_code == 200, response.text


def test_giu_toi_da_n_phien_ban_va_xoa_ban_cu_nhat(client, monkeypatch):
    login_as(client, "ver_gioi_han")
    project = client.post("/api/projects", json={"name": "Giới hạn"}, headers=csrf(client)).json()
    fake = get_settings().model_copy(update={"max_versions_per_project": 3})
    monkeypatch.setattr(projects_svc, "get_settings", lambda: fake)

    for i in range(4):
        _new_version(client, project["id"], f"Tầng {i}")

    versions = _versions(client, project["id"])
    assert [v["version_no"] for v in versions] == [5, 4, 3]
    assert versions[0]["is_current"] is True


def test_luon_giu_ban_hien_tai_khi_gioi_han_bang_mot(client, monkeypatch):
    login_as(client, "ver_mot")
    project = client.post("/api/projects", json={"name": "Một bản"}, headers=csrf(client)).json()
    fake = get_settings().model_copy(update={"max_versions_per_project": 1})
    monkeypatch.setattr(projects_svc, "get_settings", lambda: fake)

    _new_version(client, project["id"], "Bản mới")

    versions = _versions(client, project["id"])
    assert len(versions) == 1
    assert versions[0]["version_no"] == 2
    assert versions[0]["is_current"] is True


def test_duoi_gioi_han_thi_khong_xoa_gi(client):
    login_as(client, "ver_du")
    project = client.post("/api/projects", json={"name": "Ít bản"}, headers=csrf(client)).json()
    _new_version(client, project["id"], "Tầng 2")

    assert [v["version_no"] for v in _versions(client, project["id"])] == [2, 1]
