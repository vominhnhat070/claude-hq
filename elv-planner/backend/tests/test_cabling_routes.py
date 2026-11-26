"""Làn song song, polyline vuông góc, giao cắt tuyến-tuyến, đè nhãn (cabling/routes.py)."""

from __future__ import annotations

import pytest

from app.cabling import routes as R

F = "F1"


def test_mot_tuyen_khong_lech_lan():
    nodes = [(F, 0.0, 0.0), (F, 4000.0, 0.0), (F, 4000.0, 3000.0)]
    out = R.build_polylines({"A": nodes}, spacing_mm=150)
    assert out["A"] == [(F, (0.0, 0.0)), (F, (4000.0, 0.0)), (F, (4000.0, 3000.0))]


def test_hai_tuyen_chung_doan_re_trai_phai_tach_lan_150():
    # Chung đoạn (0,0)-(4000,0). A rẽ trái (+y) nên ở làn +75; B rẽ phải (-y) ở làn -75.
    a = [(F, 0.0, 0.0), (F, 4000.0, 0.0), (F, 4000.0, 3000.0)]
    b = [(F, 0.0, 0.0), (F, 4000.0, 0.0), (F, 4000.0, -3000.0)]
    out = R.build_polylines({"A": a, "B": b}, spacing_mm=150)
    assert out["A"] == [(F, (0.0, 75.0)), (F, (4000.0, 75.0)), (F, (4000.0, 3000.0))]
    assert out["B"] == [(F, (0.0, -75.0)), (F, (4000.0, -75.0)), (F, (4000.0, -3000.0))]
    assert R.count_crossings(out) == {}


def test_moi_doan_polyline_deu_vuong_goc():
    a = [(F, 0.0, 0.0), (F, 4000.0, 0.0), (F, 4000.0, 3000.0), (F, 8000.0, 3000.0)]
    b = [(F, 0.0, 0.0), (F, 4000.0, 0.0), (F, 4000.0, -3000.0)]
    out = R.build_polylines({"A": a, "B": b}, spacing_mm=150)
    for pts in out.values():
        for (_, p), (_, q) in zip(pts, pts[1:]):
            assert p[0] == pytest.approx(q[0]) or p[1] == pytest.approx(q[1])


def test_giao_cat_tuyen_tuyen_duoc_dem():
    # A nằm ngang y=0 từ x=0..4000; B thẳng đứng x=2000 từ y=-3000..3000 cắt A tại (2000,0).
    a = [(F, 0.0, 0.0), (F, 4000.0, 0.0)]
    b = [(F, 2000.0, -3000.0), (F, 2000.0, 3000.0)]
    out = R.build_polylines({"A": a, "B": b}, spacing_mm=150)
    assert R.count_crossings(out) == {("A", "B"): 1}


def test_chuyen_tang_giu_thu_tu_tang():
    nodes = [(F, 0.0, 0.0), (F, 4000.0, 0.0), ("F2", 4000.0, 0.0), ("F2", 4000.0, 3000.0)]
    out = R.build_polylines({"A": nodes}, spacing_mm=150)
    assert [f for f, _ in out["A"]] == [F, F, "F2", "F2"]


def test_chieu_dai_polyline_chi_cong_trong_mot_tang():
    pts = [(F, (0.0, 0.0)), (F, (1000.0, 0.0)), ("F2", (1000.0, 0.0)), ("F2", (1000.0, 2000.0))]
    assert R.polyline_length_mm(pts) == pytest.approx(3000.0)


def test_nhan_bi_de_len():
    boxes = {F: [("Kho", (1500.0, -200.0, 2500.0, 200.0))]}
    assert R.label_hits([(F, (0.0, 0.0)), (F, (4000.0, 0.0))], boxes) == ["Kho"]
    assert R.label_hits([(F, (0.0, 500.0)), (F, (4000.0, 500.0))], boxes) == []


def test_mau_theo_loai_thiet_bi():
    assert R.run_color("camera_dome") == "camera"
    assert R.run_color("camera_body") == "camera"
    assert R.run_color("ap") == "wifi"
    with pytest.raises(ValueError):
        R.run_color("rack")


# ---- Thuật toán làn mới: xếp làn theo thứ tự DFS của cây đường đi từ rack (giai đoạn D, bước giảm giao cắt) ----

def test_ba_tuyen_chung_doan_re_trai_phai_thang_khong_giao_cat():
    # Ca tay: chung đoạn (0,0)-(4000,0). A rẽ trái, B rẽ phải, C đi thẳng. Phải có 0 giao cắt.
    a = [(F, 0.0, 0.0), (F, 4000.0, 0.0), (F, 4000.0, 3000.0)]
    b = [(F, 0.0, 0.0), (F, 4000.0, 0.0), (F, 4000.0, -3000.0)]
    c = [(F, 0.0, 0.0), (F, 4000.0, 0.0), (F, 8000.0, 0.0)]
    out = R.build_polylines({"A": a, "B": b, "C": c}, spacing_mm=150)
    assert R.count_crossings(out) == {}


def test_re_cung_huong_o_doan_dau_khac_huong_o_doan_sau_khong_giao_cat():
    # Chung đoạn (0,0)-(4000,0)-(4000,3000). Tại (4000,3000): A rẽ phải sang đông, B rẽ trái sang tây.
    # Thứ tự id (A trước B) không được quyết định làn; làn phải theo hướng rẽ phía sau.
    shared = [(F, 0.0, 0.0), (F, 4000.0, 0.0), (F, 4000.0, 3000.0)]
    a = shared + [(F, 8000.0, 3000.0)]
    b = shared + [(F, 0.0, 3000.0)]
    out = R.build_polylines({"A": a, "B": b}, spacing_mm=150)
    assert R.count_crossings(out) == {}


def test_thu_tu_lan_khong_phu_thuoc_thu_tu_khoa_tu_dien():
    shared = [(F, 0.0, 0.0), (F, 4000.0, 0.0), (F, 4000.0, 3000.0)]
    runs = {"A": shared + [(F, 8000.0, 3000.0)], "B": shared + [(F, 0.0, 3000.0)],
            "C": shared + [(F, 4000.0, 6000.0)]}
    one = R.build_polylines(runs, spacing_mm=150)
    two = R.build_polylines(dict(reversed(list(runs.items()))), spacing_mm=150)
    assert one == two
    assert R.count_crossings(one) == {}


def test_tuyen_di_thang_sau_khi_tach_ket_thuc_dung_tam_thiet_bi():
    # A đi thẳng, B rẽ phải tại (4000,0). A kết thúc tại (8000,0) đúng tâm thiết bị, không giao cắt B.
    a = [(F, 0.0, 0.0), (F, 4000.0, 0.0), (F, 8000.0, 0.0)]
    b = [(F, 0.0, 0.0), (F, 4000.0, 0.0), (F, 4000.0, -3000.0)]
    out = R.build_polylines({"A": a, "B": b}, spacing_mm=150)
    assert out["A"][-1] == (F, (8000.0, 0.0))
    assert R.count_crossings(out) == {}
