"""Nối tường thẳng hàng (wall_merge) và chỉ số độ phủ tường của quality_report."""

from __future__ import annotations

from app.analysis import claude_code as cc
from app.analysis.wall_merge import MERGE_GAP_MM, merge_collinear


def _wall(p1, p2, thickness=350.0, confidence=0.85, confirm=False, assumed=("material",)):
    return {"id": "x", "p1": list(p1), "p2": list(p2), "thickness_mm": thickness, "material": "gach",
            "confidence": confidence, "needs_confirmation": confirm, "assumed_fields": list(assumed)}


def test_ba_doan_cach_khe_150_noi_thanh_mot():
    # Vách phía Đông tầng 1 VinFast: 3 đoạn dọc, khe 150 mm giữa các đoạn.
    walls = [_wall((32270, 5399), (32270, 10059)), _wall((32270, 10209), (32270, 15069)),
             _wall((32270, 15219), (32270, 19789))]
    out = merge_collinear(walls)
    assert len(out) == 1
    assert out[0]["p1"] == [32270, 5399] and out[0]["p2"] == [32270, 19789]


def test_khe_lon_hon_nguong_giu_nguyen_vi_la_cua():
    gap = MERGE_GAP_MM + 600
    walls = [_wall((0, 0), (3000, 0)), _wall((3000 + gap, 0), (6000 + gap, 0))]
    assert len(merge_collinear(walls)) == 2


def test_khac_do_day_khong_noi():
    walls = [_wall((0, 0), (3000, 0), thickness=350), _wall((3100, 0), (6000, 0), thickness=100)]
    assert len(merge_collinear(walls)) == 2


def test_khac_duong_tim_khong_noi():
    walls = [_wall((0, 0), (3000, 0)), _wall((3100, 200), (6000, 200))]
    assert len(merge_collinear(walls)) == 2


def test_nam_ngang_va_dung_khong_lan_nhau():
    walls = [_wall((0, 0), (3000, 0)), _wall((3000, 0), (3000, 3000))]
    assert len(merge_collinear(walls)) == 2


def test_tuong_xien_giu_nguyen():
    diag = _wall((0, 0), (3000, 3000))
    out = merge_collinear([diag])
    assert out == [diag]


def test_doan_chong_lan_noi_lai_khong_tao_khe():
    out = merge_collinear([_wall((0, 0), (3000, 0)), _wall((2500, 0), (6000, 0))])
    assert len(out) == 1 and out[0]["p2"] == [6000, 0]


def test_gop_do_tin_cay_va_can_xac_nhan():
    a = _wall((0, 0), (3000, 0), confidence=0.85)
    b = _wall((3100, 0), (6000, 0), confidence=0.7, confirm=True, assumed=("material", "thickness_mm"))
    out = merge_collinear([a, b])
    assert len(out) == 1
    assert out[0]["confidence"] == 0.7
    assert out[0]["needs_confirmation"] is True
    assert out[0]["assumed_fields"] == ["material", "thickness_mm"]


def test_khong_doi_du_lieu_vao():
    a = _wall((0, 0), (3000, 0))
    b = _wall((3100, 0), (6000, 0))
    merge_collinear([a, b])
    assert a["p2"] == [3000, 0] and b["p1"] == [3100, 0]


def test_rong_thi_tra_rong():
    assert merge_collinear([]) == []


def _room(x0, y0, x1, y1):
    return {"polygon": [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]}


def _floor(rooms, walls):
    return {"rooms": rooms, "walls": [_wall(*w) for w in walls]}


def test_do_phu_tuong_du_thi_khong_canh_bao():
    # 3 phòng 4x4 m thành hàng: tường vẽ đủ cả chu vi.
    rooms = [_room(i * 4000, 0, (i + 1) * 4000, 4000) for i in range(3)]
    walls = [((0, 0), (12000, 0)), ((0, 4000), (12000, 4000))] + [((i * 4000, 0), (i * 4000, 4000)) for i in range(4)]
    q = cc.quality_report({"plan": {"floors": [_floor(rooms, walls)]}, "warnings": []})
    assert not any("chu vi" in r for r in q["reasons"])


def test_do_phu_tuong_thieu_thi_canh_bao():
    rooms = [_room(i * 4000, 0, (i + 1) * 4000, 4000) for i in range(3)]
    walls = [((0, 0), (4000, 0)), ((12000, 0), (12000, 4000))]  # chỉ 2 nét, phủ rất ít
    q = cc.quality_report({"plan": {"floors": [_floor(rooms, walls)]}, "warnings": []})
    assert q["suggest"] is True
    assert any("chu vi" in r for r in q["reasons"])


def test_it_phong_khong_tinh_do_phu():
    rooms = [_room(0, 0, 4000, 4000)]
    q = cc.quality_report({"plan": {"floors": [_floor(rooms, [])]}, "warnings": []})
    assert not any("chu vi" in r for r in q["reasons"])
