"""CRUD dự án, quyền truy cập, xóa mềm, nhân bản, file tải lên."""

from __future__ import annotations

from app.db import get_sessionmaker
from app.db_models import Project
from app.services.uploads import uploads_dir
from tests.helpers import FORM_INPUTS, csrf, load_sample_plan, login_as


def _create(client, name="Nhà phố Quận 7", building_type="nha_pho") -> dict:
    response = client.post(
        "/api/projects",
        json={"name": name, "building_type": building_type},
        headers=csrf(client),
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_tao_du_an_co_phien_ban_dau_tien_hop_le(client):
    login_as(client, "an")

    body = _create(client, name="  Nhà phố Quận 7  ")

    assert body["name"] == "Nhà phố Quận 7"
    assert body["building_type"] == "nha_pho"
    assert body["current_version"] == 1
    assert body["plan"]["schema_version"] == "1.0"
    assert len(body["plan"]["floors"]) == 1
    assert body["owner"] == "an"


def test_loai_cong_trinh_khong_hop_le_bi_tu_choi(client):
    login_as(client, "binh")

    response = client.post(
        "/api/projects", json={"name": "X", "building_type": "lau_dai"}, headers=csrf(client)
    )

    assert response.status_code == 422


def test_ten_du_an_trong_bi_tu_choi(client):
    login_as(client, "chi")

    response = client.post("/api/projects", json={"name": "   "}, headers=csrf(client))

    assert response.status_code == 422


def test_danh_sach_chi_gom_du_an_cua_minh(client):
    login_as(client, "dung")
    mine = _create(client, name="Của Dung")
    login_as(client, "em")  # đăng nhập lại: cookie phiên đổi sang người dùng khác
    theirs = _create(client, name="Của Em")

    names = [p["name"] for p in client.get("/api/projects").json()]

    assert names == ["Của Em"]
    assert mine["id"] != theirs["id"]


def test_danh_sach_tra_ve_so_tang_va_cong_trinh(client):
    login_as(client, "gam")
    project = _create(client, name="Kho")

    item = client.get("/api/projects").json()[0]

    assert item["id"] == project["id"]
    assert item["floors"] == 1
    assert item["building_type"] == "nha_pho"
    assert item["owner"] == "gam"
    assert item["updated_at"]


def test_sua_ten_khong_tao_phien_ban_moi(client):
    login_as(client, "hieu")
    project = _create(client)

    response = client.put(
        f"/api/projects/{project['id']}", json={"name": "Đổi tên"}, headers=csrf(client)
    )

    assert response.status_code == 200
    assert response.json()["name"] == "Đổi tên"
    assert response.json()["current_version"] == 1


def test_luu_mat_bang_thay_doi_tao_phien_ban_moi(client):
    login_as(client, "khoa")
    project = _create(client)
    plan = load_sample_plan()

    response = client.put(
        f"/api/projects/{project['id']}", json={"plan": plan}, headers=csrf(client)
    )

    assert response.status_code == 200
    assert response.json()["current_version"] == 2
    assert response.json()["plan"]["project"]["id"] == plan["project"]["id"]


def test_luu_mat_bang_khong_doi_khong_tao_phien_ban(client):
    login_as(client, "lam")
    project = _create(client)
    url = f"/api/projects/{project['id']}"
    client.put(url, json={"plan": load_sample_plan()}, headers=csrf(client))

    response = client.put(url, json={"plan": load_sample_plan()}, headers=csrf(client))

    assert response.json()["current_version"] == 2


def test_luu_thiet_ke_tao_phien_ban_moi(client):
    from tests.helpers import minimal_design

    login_as(client, "mai")
    project = _create(client)
    url = f"/api/projects/{project['id']}"

    response = client.put(url, json={"design": minimal_design()}, headers=csrf(client))

    assert response.status_code == 200
    assert response.json()["current_version"] == 2
    assert response.json()["design"]["schema_version"] == "1.0"


def test_form_inputs_luu_khong_tao_phien_ban(client):
    login_as(client, "nga")
    project = _create(client)

    response = client.put(
        f"/api/projects/{project['id']}",
        json={"form_inputs": FORM_INPUTS},
        headers=csrf(client),
    )

    assert response.json()["form_inputs"] == FORM_INPUTS
    assert response.json()["current_version"] == 1


def test_nhan_ban_du_an(client):
    login_as(client, "oanh")
    project = _create(client)

    response = client.post(f"/api/projects/{project['id']}/duplicate", headers=csrf(client))

    assert response.status_code == 201
    copy = response.json()
    assert copy["id"] != project["id"]
    assert copy["name"].endswith("(bản sao)")
    assert copy["plan"] == project["plan"]
    assert copy["owner"] == "oanh"


def test_nguoi_khac_khong_nhan_ban_duoc_du_an(client):
    login_as(client, "phat")
    project = _create(client)
    login_as(client, "quang")

    response = client.post(f"/api/projects/{project['id']}/duplicate", headers=csrf(client))

    assert response.status_code == 404


def test_xoa_mem_du_an(client):
    login_as(client, "rang")
    project = _create(client)
    url = f"/api/projects/{project['id']}"

    response = client.delete(url, headers=csrf(client))

    assert response.status_code == 204
    assert client.get(url).status_code == 404
    assert client.get("/api/projects").json() == []
    with get_sessionmaker()() as db:
        row = db.get(Project, project["id"])
        assert row is not None and row.deleted_at is not None


def test_xoa_file_tai_len_xoa_ngay(client):
    login_as(client, "son")
    project = _create(client)
    folder = uploads_dir() / str(project["id"])
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "ban-ve.dxf").write_bytes(b"0\nSECTION\n")

    response = client.delete(f"/api/projects/{project['id']}/files", headers=csrf(client))

    assert response.status_code == 204
    assert not folder.exists()


