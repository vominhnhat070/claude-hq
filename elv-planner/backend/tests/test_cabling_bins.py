"""Xếp thùng cáp 305 m, first-fit giảm dần (cabling/bins.py)."""

from __future__ import annotations

import pytest

from app.cabling import bins as B


def test_ffd_co_dien_thung_10m():
    # Giảm dần: 5,5,4,4,3,3. Thùng 10 m: [5,5] | [4,4] (còn 2, không nhét được 3) | [3,3].
    out = B.pack_bins([("a", 5), ("b", 5), ("c", 4), ("d", 4), ("e", 3), ("f", 3)], bin_m=10)
    assert out["count"] == 3
    assert [[r["run_id"] for r in b["runs"]] for b in out["bins"]] == [["a", "b"], ["c", "d"], ["e", "f"]]
    assert [b["remaining_m"] for b in out["bins"]] == [0.0, 2.0, 4.0]


def test_first_fit_nhet_vao_thung_dau_tien_con_cho():
    # 200, 150, 100, 100, 50 với thùng 305: [200,100] còn 5 | [150,100,50] còn 5 -> 2 thùng.
    out = B.pack_bins([("r200", 200), ("r150", 150), ("r100a", 100), ("r100b", 100), ("r50", 50)])
    assert out["count"] == 2
    assert [r["run_id"] for r in out["bins"][0]["runs"]] == ["r200", "r100a"]
    assert [r["run_id"] for r in out["bins"][1]["runs"]] == ["r150", "r100b", "r50"]
    assert out["bins"][0]["remaining_m"] == 5.0
    assert out["bins"][1]["remaining_m"] == 5.0


def test_tuyen_dung_dung_305_m_vua_thung():
    out = B.pack_bins([("full", 305.0)])
    assert out["count"] == 1
    assert out["bins"][0]["remaining_m"] == 0.0


def test_tuyen_vuot_305_bao_loi_ro_rang():
    with pytest.raises(B.CableTooLong) as exc:
        B.pack_bins([("dai", 305.1), ("ngan", 10)])
    assert exc.value.run_id == "dai"
    assert "305" in str(exc.value)


def test_moi_tuyen_dung_mot_thung_va_khong_thung_nao_vuot():
    runs = [(f"R{i:02d}", 10 + (i * 37) % 290) for i in range(40)]
    out = B.pack_bins(runs)
    seen = [r["run_id"] for b in out["bins"] for r in b["runs"]]
    assert sorted(seen) == sorted(rid for rid, _ in runs)
    assert len(seen) == len(set(seen))
    for b in out["bins"]:
        used = sum(r["length_m"] for r in b["runs"])
        assert used <= 305.0 + 1e-9
        assert b["remaining_m"] == pytest.approx(305.0 - used, abs=1e-9)


def test_offset_tich_luy_trong_thung():
    out = B.pack_bins([("a", 100), ("b", 50)], bin_m=305)
    runs = out["bins"][0]["runs"]
    assert runs[0]["offset_m"] == 0.0
    assert runs[1]["offset_m"] == 100.0


def test_khong_co_tuyen_thi_khong_co_thung():
    assert B.pack_bins([]) == {"bins": [], "count": 0, "leftover_m": 0.0}
