"""Kiểm tra DXF xuất ra từ góc dữ liệu: layer, số thực thể, tọa độ, tiếng Việt, audit. Đọc lại bằng ezdxf.

File DXF do chính app sinh ra, nhưng việc đọc lại chạy trong tiến trình con `python -I` (cô lập, không đọc
biến môi trường hay thư mục người dùng), đúng cách đọc một file không tin cậy.

Tọa độ kỳ vọng được tính độc lập: dịch tầng (rộng + 3000 mm, góc trái dưới về gốc) viết lại trong
tests/test_data_reconcile.py. Không gọi lại hàm của app.export.dxf.
"""

from __future__ import annotations

import json
import subprocess
import sys
import unicodedata

import pytest

from app.export.dxf import build_dxf, layer_names
from tests.export_helpers import model_of
from tests.helpers import load_sample_plan
from tests.test_data_reconcile import NHA, SHOW, floor_offsets_expected, pipeline

SIX_LAYERS = ["ELV-CAMERA", "ELV-WIFI", "ELV-RACK", "ELV-CAP CAMERA", "ELV-CAP WIFI", "ELV-FOV"]
BLOCK = {"camera_dome": "ELV_DOME", "camera_body": "ELV_BODY", "ap": "ELV_AP", "rack": "ELV_RACK"}

CHILD = r"""
import json, sys
import ezdxf
doc = ezdxf.readfile(sys.argv[1])
msp = doc.modelspace()
out = {"insunits": doc.header.get("$INSUNITS", 0), "layers": sorted(l.dxf.name for l in doc.layers),
       "entities": [], "texts": []}
for e in msp:
    t = e.dxftype()
    d = {"type": t, "layer": e.dxf.layer}
    if t == "INSERT":
        d.update(name=e.dxf.name, x=e.dxf.insert.x, y=e.dxf.insert.y)
    elif t == "LWPOLYLINE":
        d.update(points=[[p[0], p[1]] for p in e.get_points(format="xy")], linetype=e.dxf.get("linetype", ""))
    elif t == "TEXT":
        d.update(text=e.dxf.text)
        out["texts"].append(e.dxf.text)
    elif t == "MTEXT":
        d.update(text=e.text)
        out["texts"].append(e.text)
    out["entities"].append(d)
aud = doc.audit()
out["audit"] = {"errors": len(aud.errors), "fixes": len(aud.fixes)}
sys.stdout.buffer.write(json.dumps(out, ensure_ascii=False).encode("utf-8"))
"""


def _audit(path) -> dict:
    proc = subprocess.run([sys.executable, "-I", "-c", CHILD, str(path)], capture_output=True, timeout=120)
    assert proc.returncode == 0, proc.stderr.decode("utf-8", "replace")[-2000:]
    return json.loads(proc.stdout.decode("utf-8"))


@pytest.fixture(scope="module")
def dxf_pack(tmp_path_factory):
    out = {}
    base = tmp_path_factory.mktemp("dxf")
    for name in (NHA, SHOW):
        plan, prop, res = pipeline(name)
        model = model_of(plan)
        path = base / f"{name}.dxf"
        path.write_bytes(build_dxf(model, "space"))
        out[name] = {"plan": plan, "model": model, "res": res, "audit": _audit(path), "path": path}
    return out


def _segments(run: dict) -> list[list[tuple[str, tuple[float, float]]]]:
    """Đoạn liên tiếp cùng tầng, bỏ đoạn chỉ có một điểm (độc lập với split_by_floor)."""
    groups: list[list] = []
    for floor, point in ((p["floor_id"], tuple(p["point"])) for p in run["polyline_mm"]):
        if groups and groups[-1][-1][0] == floor:
            groups[-1].append((floor, point))
        else:
            groups.append([(floor, point)])
    return [g for g in groups if len(g) >= 2]


@pytest.mark.parametrize("name", [NHA, SHOW])
def test_insunits_la_mm_va_audit_sach(dxf_pack, name):
    data = dxf_pack[name]["audit"]
    assert data["insunits"] == 4
    assert data["audit"]["errors"] == 0
    assert data["audit"]["fixes"] == 0


@pytest.mark.parametrize("name", [NHA, SHOW])
def test_du_6_layer_yeu_cau_ton_tai_dung_ten(dxf_pack, name):
    layers = set(dxf_pack[name]["audit"]["layers"])
    for layer in SIX_LAYERS:
        assert layer in layers, layer
    assert layer_names("space")["cap_camera"] == "ELV-CAP CAMERA"
    assert layer_names("space")["cap_wifi"] == "ELV-CAP WIFI"


@pytest.mark.parametrize("name", [NHA, SHOW])
def test_kieu_gach_duoi_van_dung_ten_layer(dxf_pack, name):
    model = dxf_pack[name]["model"]
    data = build_dxf(model, "underscore")
    path = dxf_pack[name]["path"].with_name(f"{name}.under.dxf")
    path.write_bytes(data)
    layers = set(_audit(path)["layers"])
    assert {"ELV-CAP_CAMERA", "ELV-CAP_WIFI", "ELV-CAMERA", "ELV-WIFI"} <= layers


@pytest.mark.parametrize("name", [NHA, SHOW])
def test_so_thuc_the_moi_layer_khop_thiet_bi_va_tuyen(dxf_pack, name):
    pack = dxf_pack[name]
    ents = pack["audit"]["entities"]
    model = pack["model"]
    res = pack["res"]
    cams = [d for d in model.devices if d["type"] in ("camera_dome", "camera_body")]
    aps = [d for d in model.devices if d["type"] == "ap"]
    racks = [d for d in model.devices if d["type"] == "rack"]

    def count(layer, typ, **kw):
        return sum(1 for e in ents if e["layer"] == layer and e["type"] == typ and all(e.get(k) == v for k, v in kw.items()))

    assert count("ELV-CAMERA", "INSERT") == len(cams)
    assert count("ELV-WIFI", "INSERT") == len(aps)
    assert count("ELV-RACK", "INSERT") == len(racks)
    assert count("ELV-WIFI", "CIRCLE") == sum(1 for d in aps if d.get("coverage"))

    reachable = [r for r in res["runs"] if r["tia_status"] != "khong_co_duong"]
    cam_runs = [r for r in reachable if r["device_type"] in ("camera_dome", "camera_body")]
    ap_runs = [r for r in reachable if r["device_type"] == "ap"]
    assert count("ELV-CAP CAMERA", "LWPOLYLINE") == sum(len(_segments(r)) for r in cam_runs)
    assert count("ELV-CAP WIFI", "LWPOLYLINE") == sum(len(_segments(r)) for r in ap_runs)

    fov_cams = [d for d in cams if d.get("fov")]
    assert count("ELV-FOV", "LWPOLYLINE", linetype="DASHED") == len(fov_cams)


@pytest.mark.parametrize("name", [NHA, SHOW])
def test_toa_do_khop_mat_bang_sai_so_0(dxf_pack, name):
    pack = dxf_pack[name]
    plan, model, res = pack["plan"], pack["model"], pack["res"]
    offs = floor_offsets_expected(plan)
    ents = pack["audit"]["entities"]

    # Thiết bị: điểm chèn của khối = (x, y) + khoảng dịch của tầng.
    want = sorted((BLOCK[d["type"]], round(d["x"] + offs[d["floor_id"]][0], 6), round(d["y"] + offs[d["floor_id"]][1], 6))
                  for d in model.devices if d["type"] in BLOCK)
    got = sorted((e["name"], round(e["x"], 6), round(e["y"], 6)) for e in ents if e["type"] == "INSERT"
                 and e["name"] in BLOCK.values())
    assert got == want

    # Tuyến: mọi đỉnh của polyline cáp trùng đường đi trên mặt bằng đã dịch tầng.
    reachable = [r for r in res["runs"] if r["tia_status"] != "khong_co_duong"]
    want_cable = []
    for run in reachable:
        layer = "ELV-CAP CAMERA" if run["device_type"] in ("camera_dome", "camera_body") else "ELV-CAP WIFI"
        for seg in _segments(run):
            pts = [(round(p[0] + offs[f][0], 6), round(p[1] + offs[f][1], 6)) for f, p in seg]
            want_cable.append((layer, pts))
    got_cable = []
    for e in ents:
        if e["type"] == "LWPOLYLINE" and e["layer"] in ("ELV-CAP CAMERA", "ELV-CAP WIFI"):
            got_cable.append((e["layer"], [(round(x, 6), round(y, 6)) for x, y in e["points"]]))
    assert sorted(got_cable) == sorted(want_cable)


@pytest.mark.parametrize("name", [NHA, SHOW])
def test_tang_2_dich_dung_khoang_cach(dxf_pack, name):
    """Tầng sau dịch sang phải: rộng tầng lớn nhất + 3000 mm. Tầng đầu góc trái về gốc x = 0."""
    plan = dxf_pack[name]["plan"]
    offs = floor_offsets_expected(plan)
    if len(plan["floors"]) < 2:
        pytest.skip("nhà một tầng: không có tầng thứ hai để dịch")
    f1, f2 = plan["floors"][0]["id"], plan["floors"][1]["id"]

    def span(fl):
        xs = [p[0] for r in fl["rooms"] for p in r["polygon"]]
        return min(xs), max(xs)

    width = max(span(fl)[1] - span(fl)[0] for fl in plan["floors"])
    assert offs[f2][0] - offs[f1][0] == pytest.approx(width + 3000.0, abs=1e-9)
    assert span(plan["floors"][0])[0] + offs[f1][0] == pytest.approx(0.0, abs=1e-9)


@pytest.mark.parametrize("name", [NHA, SHOW])
def test_chuoi_tieng_viet_nfc_va_co_nhan_phong(dxf_pack, name):
    pack = dxf_pack[name]
    plan = pack["plan"]
    texts = pack["audit"]["texts"]
    for t in texts:
        assert unicodedata.normalize("NFC", t) == t, t
    joined = "\n".join(texts)
    for fl in plan["floors"]:
        assert fl["name"].upper() in joined, fl["name"]
        for room in fl["rooms"]:
            assert unicodedata.normalize("NFC", room["name"]) in joined, room["name"]
            area = f"{float(room['area_m2']):.1f}".replace(".", ",")
            assert f"{area} m²" in joined, room["name"]
    assert "ĐƠN VỊ BẢN VẼ: mm (INSUNITS = 4)" in joined
    assert "DỰ ÁN: " in joined


@pytest.mark.parametrize("name", [NHA, SHOW])
def test_nhan_cap_co_ma_thiet_bi_va_chieu_dai(dxf_pack, name):
    pack = dxf_pack[name]
    res = pack["res"]
    texts = pack["audit"]["texts"]
    reachable = [r for r in res["runs"] if r["tia_status"] != "khong_co_duong"]
    for run in reachable:
        code = run["device_code"]
        assert any(t.startswith(f"{code}: ") and t.endswith(" m") for t in texts), code
