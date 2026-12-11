"""Đọc thiết bị ELV đã vẽ (camera, AP, ổ mạng, rack, trục đứng, máng cáp) từ DXF theo quy ước tên."""

from __future__ import annotations

from pathlib import Path

import ezdxf
import pytest

from app.analysis import elv_layout as E
from app.analysis.dxf_reader import analyze_dxf

TMP_DIR = Path(__file__).resolve().parent / ".tmp_dxf"


def _save(doc, name):
    TMP_DIR.mkdir(exist_ok=True)
    path = TMP_DIR / name
    doc.saveas(str(path))
    return path


def _floor(msp, dx, label):
    """Một mặt bằng 8x6 m tại dịch dx: bốn tường và nhãn phòng."""
    for x0, y0, x1, y1 in ((0, 0, 8000, 200), (0, 5800, 8000, 6000), (0, 0, 200, 6000), (7800, 0, 8000, 6000)):
        msp.add_lwpolyline([(dx + x0, y0), (dx + x1, y0), (dx + x1, y1), (dx + x0, y1)], close=True,
                           dxfattribs={"layer": "TUONG"})
    msp.add_text(label, dxfattribs={"height": 200, "layer": "I-A-ANNO-TEXT"}).set_placement((dx + 3000, 3000))


@pytest.mark.parametrize("name,layer,expected", [
    ("CameraDome", "0.CCTV", "camera_dome"),
    ("camera-bullet-01", "ELV", "camera_body"),
    ("AccessPoint", "0.Wifi", "ap"),
    ("Elv- O cam mang rj45", "0.DATA", "data"),  # chứa "cam" nhưng là ổ mạng
    ("xyz", "0.CCTV", "camera_dome"),
    ("xyz", "A-WIFI", "ap"),
    ("AP", "ELV", "ap"),
    ("Sofa", "I-A-FURN-OTLN", None),
    ("dining (2)", "I-A-FURN-OTLN", None),
    ("camphor", "I-A-FURN", None),
])
def test_phan_loai_thiet_bi_theo_ten(name, layer, expected):
    assert E.classify_device(name, layer) == expected


def _two_floor_doc():
    doc = ezdxf.new("R2013", setup=True)
    doc.units = 4
    msp = doc.modelspace()
    _floor(msp, 0, "PHÒNG KHÁCH")
    _floor(msp, 42000, "PHÒNG LÀM VIỆC")  # tầng 2 vẽ cạnh tầng 1, lệch 42 m
    for block in ("CameraDome", "AccessPoint", "Elv- O cam mang rj45"):
        doc.blocks.new(block)
    layers = {"CameraDome": "0.CCTV", "AccessPoint": "0.Wifi", "Elv- O cam mang rj45": "0.DATA"}
    for dx in (0, 42000):
        msp.add_blockref("CameraDome", (dx + 1500, 4500), dxfattribs={"layer": layers["CameraDome"]})
        msp.add_blockref("AccessPoint", (dx + 4000, 3000), dxfattribs={"layer": layers["AccessPoint"]})
        msp.add_blockref("Elv- O cam mang rj45", (dx + 6000, 1000),
                         dxfattribs={"layer": layers["Elv- O cam mang rj45"]})
        msp.add_circle((dx + 2000, 1000), 250, dxfattribs={"layer": "ELV-RACK"})  # trục đứng: cùng vị trí tương đối
        msp.add_lwpolyline([(dx + 6200, 3200), (dx + 6800, 3200), (dx + 6800, 3900), (dx + 6200, 3900)], close=True,
                           dxfattribs={"layer": "ELV-MANG CAP"})
    # tủ rack chỉ ở tầng 2
    msp.add_lwpolyline([(42000 + 6800, 800), (42000 + 7400, 800), (42000 + 7400, 1400), (42000 + 6800, 1400)],
                       close=True, dxfattribs={"layer": "ELV-RACK"})
    # chú giải ngoài mặt bằng: phải bị bỏ
    msp.add_blockref("CameraDome", (6000, -30000), dxfattribs={"layer": "0.CCTV"})
    return doc


def test_doc_thiet_bi_rack_truc_dung_may_hai_tang_ve_canh_nhau():
    result = analyze_dxf(_save(_two_floor_doc(), "elv-two-floors.dxf"))
    layout = result["elv_layout"]
    by_type = {}
    for d in layout["devices"]:
        by_type.setdefault((d["floor_id"], d["type"]), []).append(d)
    assert len(by_type[("F1", "camera_dome")]) == 1 and len(by_type[("F2", "camera_dome")]) == 1
    assert len(by_type[("F1", "ap")]) == 1 and len(by_type[("F2", "ap")]) == 1
    assert [d["floor_id"] for d in layout["data_outlets"]] == ["F1", "F2"]
    assert len(layout["devices"]) == 4  # camera và AP của hai tầng; camera chú giải ngoài mặt bằng bị bỏ
    assert layout["rack"]["floor_id"] == "F2" and layout["rack"]["type"] == "rack"
    assert layout["rack"]["room_name"]  # rack nằm trong phòng
    assert {t["floor_id"] for t in layout["trays"]} == {"F1", "F2"}
    cam = by_type[("F1", "camera_dome")][0]
    assert cam["room_name"] == "PHÒNG KHÁCH" and cam["id"] == "CAM-D01"


def test_truc_dung_hai_tang_duoc_ghep_theo_vi_tri_tuong_doi_va_vao_mat_bang():
    result = analyze_dxf(_save(_two_floor_doc(), "elv-risers.dxf"))
    floors = {f["id"]: f for f in result["plan"]["floors"]}
    r1, r2 = floors["F1"]["risers"], floors["F2"]["risers"]
    assert len(r1) == 1 and len(r2) == 1
    assert r1[0]["id"] == r2[0]["id"] == "TD-01"
    assert r1[0]["through_floor_ids"] == ["F1", "F2"]
    # vị trí riêng từng tầng, lệch nhau theo tọa độ tầng
    assert abs(r2[0]["position_mm"][0] - r1[0]["position_mm"][0] - 42000) < 1.0


def test_khong_co_muc_elv_thi_khong_co_elv_layout_va_truc_rong():
    doc = ezdxf.new("R2013", setup=True)
    doc.units = 4
    _floor(doc.modelspace(), 0, "PHÒNG KHÁCH")
    result = analyze_dxf(_save(doc, "elv-none.dxf"))
    assert "elv_layout" not in result
    assert result["plan"]["floors"][0]["risers"] == []


def test_block_thiet_bi_khong_duoc_bung_thanh_tuong():
    """Nét bên trong block camera (hình chữ nhật mỏng) không được tính là tường."""
    doc = ezdxf.new("R2013", setup=True)
    doc.units = 4
    _floor(doc.modelspace(), 0, "PHÒNG KHÁCH")
    block = doc.blocks.new("CameraDome")
    block.add_lwpolyline([(0, 0), (4000, 0), (4000, 150), (0, 150)], close=True, dxfattribs={"layer": "0"})
    doc.modelspace().add_blockref("CameraDome", (2000, 2000), dxfattribs={"layer": "0.CCTV"})
    walls = analyze_dxf(_save(doc, "elv-noflatten.dxf"))["plan"]["floors"][0]["walls"]
    assert len(walls) <= 4


def test_mot_tang_co_truc_dung_khong_canh_bao_thieu_tang():
    doc = ezdxf.new("R2013", setup=True)
    doc.units = 4
    msp = doc.modelspace()
    _floor(msp, 0, "PHÒNG KHÁCH")
    msp.add_circle((2000, 1000), 250, dxfattribs={"layer": "ELV-RACK"})
    result = analyze_dxf(_save(doc, "elv-one-floor.dxf"))
    assert "elv_riser_single_floor" not in [w["code"] for w in result["warnings"]]


def test_dau_cuoi_hai_tang_ve_canh_nhau_rack_tang_hai_moi_tuyen_tang_mot_co_duong():
    """Bản vẽ hai tầng vẽ cạnh nhau (lệch 42 m), rack ở tầng 2: đọc bản vẽ rồi tính cáp, tầng 1 phải đi lên được."""
    from app.cabling.service import compute_cabling
    from app.design.proposal import build_proposal_from_drawing

    result = analyze_dxf(_save(_two_floor_doc(), "elv-e2e.dxf"))
    proposal = build_proposal_from_drawing(result["plan"], result["elv_layout"])
    assert proposal["source"] == "drawing"
    assert proposal["rack"]["floor_id"] == "F2"
    assert not [w for w in proposal["warnings"] if w.get("severity") == "error"]
    out = compute_cabling(result["plan"], {"devices": proposal["devices"], "cable_runs": []}, None)
    runs = {r["device_id"]: r for r in out["runs"]}
    assert len(runs) == 4  # camera và AP, mỗi tầng một
    assert all(r["tia_status"] != "khong_co_duong" for r in runs.values())
    f1 = [r for r in runs.values() if r["floor_id"] == "F1"]
    assert f1 and all(r["vertical_mm"] > 3000.0 for r in f1)  # có đoạn đứng giữa hai tầng


def test_de_xuat_tu_ban_ve_khong_co_rack_thi_de_xuat_rack():
    from app.design.proposal import build_proposal_from_drawing

    doc = ezdxf.new("R2013", setup=True)
    doc.units = 4
    msp = doc.modelspace()
    _floor(msp, 0, "PHÒNG KHO")
    doc.blocks.new("CameraDome")
    msp.add_blockref("CameraDome", (1500, 4500), dxfattribs={"layer": "0.CCTV"})
    result = analyze_dxf(_save(doc, "elv-norack.dxf"))
    proposal = build_proposal_from_drawing(result["plan"], result["elv_layout"])
    assert proposal["rack"]["device_id"] == "RACK-01"
    assert "rack_de_xuat" in [w["code"] for w in proposal["warnings"]]


def test_de_xuat_tu_ban_ve_khong_co_thiet_bi_bao_loi():
    from app.design.proposal import NoPlanError, build_proposal_from_drawing

    doc = ezdxf.new("R2013", setup=True)
    doc.units = 4
    _floor(doc.modelspace(), 0, "PHÒNG KHO")
    result = analyze_dxf(_save(doc, "elv-nodev.dxf"))
    with pytest.raises(NoPlanError):
        build_proposal_from_drawing(result["plan"], result.get("elv_layout"))


def test_rack_ve_5_diem_quay_ve_diem_dau_khong_bat_co_khep_kin_van_nhan_duoc():
    doc = ezdxf.new("R2013", setup=True)
    doc.units = 4
    msp = doc.modelspace()
    _floor(msp, 0, "PHÒNG KHO")
    pts = [(6200, 800), (6800, 800), (6800, 1400), (6200, 1400), (6200, 800)]
    msp.add_lwpolyline(pts, close=False, dxfattribs={"layer": "ELV-RACK"})
    layout = analyze_dxf(_save(doc, "elv-rack-open.dxf"))["elv_layout"]
    assert layout["rack"] is not None
    assert abs(layout["rack"]["x"] - 6500) < 1 and abs(layout["rack"]["y"] - 1100) < 1
