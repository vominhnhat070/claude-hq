"""Kiểm tra TIA-568, ống luồn, máng cáp, cáp điện (cabling/tia.py)."""

from __future__ import annotations

import math

import pytest

from app.cabling import tia as T

CONDUITS = {"D16": 12.5, "D20": 16.0, "D25": 20.0}
TRAYS = [(100, 50), (200, 50), (300, 50), (400, 50)]


def test_nguong_80_va_90_m():
    assert T.run_tia_status(79.9)["status"] == "ok"
    assert T.run_tia_status(80.0)["status"] == "warning"
    assert T.run_tia_status(90.0)["status"] == "warning"  # đúng 90 không vượt
    red = T.run_tia_status(90.1)
    assert red["status"] == "error"
    assert red["code"] == "vuot_90m"
    assert "90" in red["message"]


def test_khong_co_duong_di_la_loi_rieng():
    out = T.run_tia_status(None, path_found=False)
    assert out["status"] == "error"
    assert out["code"] == "khong_co_duong"


def test_ong_chon_co_nho_nhat_dat_40_pct():
    # Cáp 6 mm: D16 n*36/156,25 ; D20 n*36/256 ; D25 n*36/400.
    assert T.choose_conduit(1, 6.0, CONDUITS, 40) == "D16"   # 23 %
    assert T.choose_conduit(2, 6.0, CONDUITS, 40) == "D20"   # D16 46 % loại, D20 28 %
    assert T.choose_conduit(4, 6.0, CONDUITS, 40) == "D25"   # D20 56 % loại, D25 36 %
    assert T.choose_conduit(5, 6.0, CONDUITS, 40) is None    # D25 45 % vượt 40 %


def test_cong_thuc_lap_day_dung():
    assert T.conduit_fill(4, 6.0, 20.0) == pytest.approx(4 * 36 / 400)
    assert T.tray_fill(5, 6.0, 100.0, 50.0) == pytest.approx(5 * math.pi * 36 / 4 / 5000)


def test_mang_cap_chon_co_dat_50_pct():
    assert T.choose_tray(5, 6.0, TRAYS, 50) == (100, 50)
    # 100 cáp ở 100x50: 2827/5000 = 56 % vượt, 200x50: 28 % đạt.
    assert T.choose_tray(100, 6.0, TRAYS, 50) == (200, 50)
    assert T.choose_tray(10000, 6.0, TRAYS, 50) is None


def test_ha_tang_theo_doan_truc_chinh():
    # e1: 10 m, 2 cáp -> ống D20. e2: 5 m, 5 cáp -> máng 100x50. e3: 2 m, 90 cáp -> máng 200x50.
    edges = {"e1": (10000.0, 2), "e2": (5000.0, 5), "e3": (2000.0, 90)}
    out = T.infrastructure(edges, cable_mm=6.0, conduit_sizes=CONDUITS, conduit_max_fill_pct=40,
                           tray_sizes=TRAYS[:2], tray_max_fill_pct=50)
    kinds = {s["edge"]: (s["kind"], s["size"]) for s in out["segments"]}
    assert kinds["e1"] == ("ong", "D20")
    assert kinds["e2"] == ("mang", (100, 50))
    assert kinds["e3"] == ("mang", (200, 50))
    assert out["errors"] == []
    assert out["conduit_m"] == pytest.approx(10.0)
    assert out["tray_m"] == pytest.approx(7.0)


def test_ha_tang_khong_du_bao_loi_theo_doan():
    out = T.infrastructure({"e1": (1000.0, 5000)}, cable_mm=6.0, conduit_sizes={"D16": 12.5},
                           conduit_max_fill_pct=40, tray_sizes=[(100, 50)], tray_max_fill_pct=50)
    assert out["errors"] and out["errors"][0]["ref"] == "e1"


def test_cap_dien_chua_co_du_lieu_ghi_chua_kiem_tra():
    out = T.power_clearance({"A": [("F1", (0.0, 0.0), (4000.0, 0.0))]}, power_segments=None)
    assert out["status"] == "chua_kiem_tra"
    assert out["message"] == "chưa kiểm tra được, cần hiện trường"


def test_cap_dien_duoi_200_mm_bi_liet_ke():
    run = {"A": [("F1", (0.0, 0.0), (4000.0, 0.0))]}
    bad = T.power_clearance(run, power_segments=[("F1", (0.0, 150.0), (4000.0, 150.0))])
    assert bad["status"] == "canh_bao"
    assert bad["violations"] == [{"run_id": "A", "min_gap_mm": 150.0}]
    ok = T.power_clearance(run, power_segments=[("F1", (0.0, 250.0), (4000.0, 250.0))])
    assert ok["status"] == "ok" and ok["violations"] == []
