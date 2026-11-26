"""Phiên bản bất biến: liệt kê, khôi phục tạo phiên bản mới."""

from __future__ import annotations

from tests.helpers import csrf, load_sample_plan, login_as


def _project_with_two_versions(client) -> tuple[int, dict]:
    login_as(client, "versions_user")
    created = client.post("/api/projects", json={"name": "Có lịch sử"}, headers=csrf(client))
    project_id = created.json()["id"]
    plan_v2 = load_sample_plan()
    plan_v2["floors"][0]["name"] = "Tầng sửa đổi"
    client.put(f"/api/projects/{project_id}", json={"plan": plan_v2}, headers=csrf(client))
    return project_id, plan_v2


def test_danh_sach_phien_ban_moi_nhat_truoc(client):
    project_id, _ = _project_with_two_versions(client)

    versions = client.get(f"/api/projects/{project_id}/versions").json()

    assert [v["version_no"] for v in versions] == [2, 1]
    assert versions[0]["is_current"] is True
    assert versions[1]["is_current"] is False
    assert versions[0]["created_by"] == "versions_user"
    assert versions[0]["rules_version"] == "1.0.0"


def test_khoi_phuc_tao_phien_ban_moi_va_dat_lam_hien_tai(client):
    project_id, _ = _project_with_two_versions(client)
    original_plan = client.get(f"/api/projects/{project_id}/versions").json()  # bảo đảm có 2 bản
    assert len(original_plan) == 2

    response = client.post(f"/api/projects/{project_id}/versions/1/restore", headers=csrf(client))

    assert response.status_code == 200
    body = response.json()
    assert body["current_version"] == 3
    assert body["plan"]["floors"][0]["name"] == "Tầng 1"
    assert len(client.get(f"/api/projects/{project_id}/versions").json()) == 3


def test_khoi_phuc_phien_ban_khong_ton_tai_tra_404(client):
    project_id, _ = _project_with_two_versions(client)

    response = client.post(f"/api/projects/{project_id}/versions/99/restore", headers=csrf(client))

    assert response.status_code == 404
    assert "phiên bản" in response.json()["detail"]
