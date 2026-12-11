"""Xuất DXF: đọc lại bằng ezdxf, kiểm layer bắt buộc, số thực thể từng layer khớp dữ liệu, INSUNITS=4, audit sạch,
tiếng Việt đọc lại đúng, nhiều tầng dịch ngang."""

from __future__ import annotations

import io
from collections import Counter

import ezdxf
import pytest

from app.design import geometry as g
from app.export import dxf as dxf_mod
from app.export.model import floor_offsets
from tests.export_helpers import model_of
from tests.helpers import load_sample_plan

REQUIRED_LAYERS = {
    "ELV-CAMERA": 1, "ELV-WIFI": 5, "ELV-RACK": 6,
    "ELV-CAP CAMERA": 1, "ELV-CAP WIFI": 5,
}


def _read(data: bytes):
    return ezdxf.read(io.StringIO(data.decode("utf-8")))


def _count(doc, layer: str, dxftype: str) -> int:
    return sum(1 for e in doc.modelspace() if e.dxf.layer == layer and e.dxftype() == dxftype)


@pytest.fixture(scope="module")
def nha_o():
    model = model_of()
    data = dxf_mod.build_dxf(model)
    return model, _read(data), data


@pytest.fixture(scope="module")
def showroom():
    plan = load_sample_plan("showroom-2-tang.plan.json")
    model = model_of(plan, name="Showroom mẫu")
    return model, _read(dxf_mod.build_dxf(model))


def test_mo_lai_duoc_va_audit_sach(nha_o):
    _, doc, _ = nha_o
    assert doc.dxfversion == "AC1024"  # R2010
    assert not doc.audit().has_errors


def test_insunits_la_mm(nha_o):
    _, doc, _ = nha_o
    assert doc.header["$INSUNITS"] == 4


def test_co_du_layer_bat_buoc_va_mau(nha_o):
    _, doc, _ = nha_o
    for name, color in REQUIRED_LAYERS.items():
        assert name in doc.layers, name
        assert doc.layers.get(name).dxf.color == color, name
    for name in ("MB-TUONG", "MB-CUA", "MB-TEN-PHONG", "MB-KICH-THUOC", "MB-KHUNG"):
        assert name in doc.layers, name


def test_layer_kieu_gach_duoi(nha_o):
    model, _, _ = nha_o
    data = dxf_mod.build_dxf(model, layer_style="underscore")
    doc = _read(data)
    assert "ELV-CAP_CAMERA" in doc.layers and "ELV-CAP_WIFI" in doc.layers
    assert "ELV-CAP CAMERA" not in doc.layers
    assert not any(" " in layer.dxf.name for layer in doc.layers)


def test_so_thuc_the_moi_layer_khop_du_lieu(nha_o):
    model, doc, _ = nha_o
    cams = model.cameras
    aps = model.aps
    assert _count(doc, "ELV-CAMERA", "INSERT") == len(cams)
    assert _count(doc, "ELV-WIFI", "INSERT") == len(aps)
    assert _count(doc, "ELV-RACK", "INSERT") == len(model.racks)

    cam_segments = dxf_mod.run_segments(model, "camera")
    ap_segments = dxf_mod.run_segments(model, "ap")
    assert _count(doc, "ELV-CAP CAMERA", "LWPOLYLINE") == len(cam_segments)
    assert _count(doc, "ELV-CAP WIFI", "LWPOLYLINE") == len(ap_segments)
    # Mỗi tuyến có đường đi có một nhãn tên và chiều dài.
    tags = [e for e in doc.modelspace() if e.dxf.layer in ("ELV-CAP CAMERA", "ELV-CAP WIFI") and e.dxftype() == "TEXT"]
    assert len(tags) == len(model.reachable_runs)


def test_khong_ve_vung_nhin_va_vung_phu(showroom):
    model, doc = showroom
    assert any(d.get("fov") for d in model.cameras) and any(d.get("coverage") for d in model.aps)
    assert "ELV-FOV" not in doc.layers
    assert not [e for e in doc.modelspace() if e.dxf.layer in ("ELV-CAMERA", "ELV-WIFI") and e.dxftype() in ("CIRCLE", "LWPOLYLINE")]


def test_ky_hieu_lay_tu_ban_ve_nguoi_dung(nha_o):
    _, doc, _ = nha_o
    assert [e.dxf.text for e in doc.blocks["ELV_AP"] if e.dxftype() == "TEXT"] == ["WIFI"]
    assert len(list(doc.blocks["ELV_DOME"])) == len(dxf_mod.SYMBOLS["camera"]["entities"])


def test_ten_camera_va_ap_chu_lon_nam_ngang(nha_o):
    model, doc, _ = nha_o
    for layer, devices in (("ELV-CAMERA", model.cameras), ("ELV-WIFI", model.aps)):
        texts = [e for e in doc.modelspace() if e.dxf.layer == layer and e.dxftype() == "TEXT"]
        assert sorted(e.dxf.text for e in texts) == sorted(d["code"] for d in devices)
        assert all(e.dxf.height == 400 and e.dxf.rotation == 0 for e in texts)

def test_ky_hieu_thiet_bi_la_block_hop_le(nha_o):
    _, doc, _ = nha_o
    names = {e.dxf.name for e in doc.modelspace() if e.dxftype() == "INSERT"}
    assert names and all(n in doc.blocks for n in names)
    for name in names:
        assert len(list(doc.blocks[name])) >= 1


def test_tuong_cua_ten_phong_kich_thuoc(nha_o):
    model, doc, _ = nha_o
    walls = [e for e in doc.modelspace() if e.dxf.layer == "MB-TUONG"]
    assert len(walls) >= sum(len(fl["walls"]) for fl in model.floors)
    rooms = [e for e in doc.modelspace() if e.dxf.layer == "MB-TEN-PHONG" and e.dxftype() == "MTEXT"]
    assert len(rooms) == sum(len(fl["rooms"]) for fl in model.floors)
    dims = sum(len(fl.get("dimensions", [])) for fl in model.floors)
    dim_texts = [e for e in doc.modelspace() if e.dxf.layer == "MB-KICH-THUOC" and e.dxftype() == "TEXT"]
    assert len(dim_texts) == dims


def test_ten_phong_tieng_viet_doc_lai_dung(nha_o):
    model, doc, _ = nha_o
    texts = " | ".join(e.text for e in doc.modelspace() if e.dxftype() == "MTEXT")
    for fl in model.floors:
        for room in fl["rooms"]:
            assert room["name"] in texts, room["name"]
    assert "m²" in texts


def test_nhan_tieng_viet_text_doc_lai_dung(nha_o):
    model, doc, _ = nha_o
    texts = [e.dxf.text for e in doc.modelspace() if e.dxftype() == "TEXT"]
    assert any(code in " ".join(texts) for code in [d["code"] for d in model.cameras])
    assert any("Tầng 1" in t for t in texts)


def test_khung_ten_co_du_thong_tin(nha_o):
    model, doc, _ = nha_o
    texts = " | ".join(e.dxf.text for e in doc.modelspace() if e.dxftype() == "TEXT")
    assert model.project_name in texts
    assert model.author in texts
    assert "20/11/2026" in texts


def test_nhieu_tang_dich_ngang_va_rack_ghi_tang(showroom):
    model, doc = showroom
    offsets = floor_offsets(model.plan)
    f1, f2 = model.floors[0]["id"], model.floors[1]["id"]
    assert offsets[f2][0] > offsets[f1][0]
    texts = [e.dxf.text for e in doc.modelspace() if e.dxftype() == "TEXT"]
    for fl in model.floors:
        assert any(fl["name"].upper() in t for t in texts), fl["name"]
    rack_texts = [e.dxf.text for e in doc.modelspace() if e.dxf.layer == "ELV-RACK" and e.dxftype() == "TEXT"]
    assert len(rack_texts) == len(model.racks)
    assert all(any(fl["name"] in t for fl in model.floors) for t in rack_texts)
    # Thực thể tầng 2 nằm bên phải tầng 1.
    xs1 = [e.dxf.insert.x for e in doc.modelspace() if e.dxftype() == "INSERT" and e.dxf.layer == "ELV-CAMERA"
           and e.dxf.insert.x < offsets[f2][0]]
    xs2 = [e.dxf.insert.x for e in doc.modelspace() if e.dxftype() == "INSERT" and e.dxf.layer == "ELV-CAMERA"
           and e.dxf.insert.x >= offsets[f2][0] - 1]
    assert xs1 and xs2


def test_khung_ten_va_chu_giai_co_mat(nha_o):
    _, doc, _ = nha_o
    frame = [e for e in doc.modelspace() if e.dxf.layer == "MB-KHUNG"]
    assert len(frame) >= 5


def test_gia_tri_so_thap_phan_co_dau_phay(nha_o):
    model, doc, _ = nha_o
    tags = [e.dxf.text for e in doc.modelspace() if e.dxftype() == "TEXT" and e.dxf.layer == "ELV-CAP CAMERA"]
    assert tags and all(" m" in t for t in tags)
    assert all("," in t or "." not in t for t in tags)  # chiều dài dùng dấu phẩy thập phân
