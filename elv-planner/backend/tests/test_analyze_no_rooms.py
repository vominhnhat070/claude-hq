"""Mục 0 giai đoạn B: DXF không có phòng nào đọc được thì analyze trả 422 tiếng Việt.

Mô phỏng (mock) không bị ảnh hưởng: chỉ nhánh DXF thật mới kiểm tra số phòng.
"""

from __future__ import annotations

import ezdxf
import pytest

from tests.helpers import csrf, login_as


def _project(client) -> int:
    response = client.post("/api/projects", json={"name": "Bản vẽ trống", "building_type": "nha_o"},
                           headers=csrf(client))
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _dxf_bytes(populate) -> bytes:
    import io

    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = 4
    populate(doc.modelspace())
    buf = io.StringIO()
    doc.write(buf)
    return buf.getvalue().encode("utf-8")


def _upload(client, project_id, name, data) -> str:
    response = client.post(f"/api/projects/{project_id}/upload",
                           files={"file": (name, data, "application/octet-stream")}, headers=csrf(client))
    assert response.status_code == 201, response.text
    return response.json()["file_id"]


def _analyze(client, project_id, file_id, **extra):
    return client.post(f"/api/projects/{project_id}/analyze", json={"file_id": file_id, **extra},
                       headers=csrf(client))


@pytest.fixture
def owner(client):
    login_as(client, "an-trong")
    return _project(client)


def test_dxf_rong_thuc_the_tra_422_tieng_viet(client, owner):
    file_id = _upload(client, owner, "trong.dxf", _dxf_bytes(lambda msp: None))

    response = _analyze(client, owner, file_id)

    assert response.status_code == 422, response.text
    assert response.json() == {"detail": "Không tìm thấy phòng nào trong bản vẽ"}


def test_dxf_co_tuong_nhung_khong_co_nhan_phong_tra_422(client, owner):
    def walls(msp):
        msp.add_line((0, 0), (4000, 0), dxfattribs={"layer": "TUONG"})
        msp.add_line((4000, 0), (4000, 3000), dxfattribs={"layer": "TUONG"})

    file_id = _upload(client, owner, "khong-nhan.dxf", _dxf_bytes(walls))

    response = _analyze(client, owner, file_id)

    assert response.status_code == 422, response.text
    assert response.json()["detail"] == "Không tìm thấy phòng nào trong bản vẽ"


def test_mo_phong_anh_khong_bi_chan_boi_kiem_tra_phong(client, owner):
    """Mô phỏng (mock) với ảnh không đọc bản vẽ DXF nên không bị chặn bởi kiểm tra số phòng."""
    import io

    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (1000, 800), (255, 255, 255)).save(buf, format="PNG")
    file_id = _upload(client, owner, "anh.png", buf.getvalue())

    response = _analyze(client, owner, file_id, mock=True)

    assert response.status_code == 200, response.text
    assert response.json()["plan"]["floors"]
