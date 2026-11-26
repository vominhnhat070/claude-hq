"""Đồ thị trục trên trần (cabling/graph.py): Manhattan, cửa, trục đứng, cầu thang, Dijkstra."""

from __future__ import annotations

from app.cabling import graph as G
from tests.design_fixtures import floor, plan_of, rect_room, rect_walls


def _two_rooms_one_door():
    """Kho (0..4000) và phòng khách (4000..8000), tường x=4000, cửa đi tâm (4000,1000) rộng 800."""
    rooms = [rect_room("K", "Kho", "kho", 0, 0, 4000, 4000),
             rect_room("PK", "Phòng khách", "phong_khach", 4000, 0, 8000, 4000)]
    wall = {"id": "W1", "p1": [4000, 0], "p2": [4000, 4000], "thickness_mm": 200,
            "material": "gach", "confidence": 0.9, "needs_confirmation": False}
    door = {"id": "O1", "kind": "cua_di", "wall_id": "W1", "center_mm": [4000, 1000], "width_mm": 800,
            "role": "phu", "confidence": 0.9}
    walls = rect_walls("OUT", 0, 0, 8000, 4000) + [wall]
    return plan_of([floor("F1", "Tầng 1", 0, rooms, walls, openings=[door])])


def test_duong_thang_qua_tuong_bi_phat_nen_di_qua_cua():
    # Đích (7000,1000). Thẳng: (1000,3000)->(7000,3000)->(7000,1000) = 8000 + phạt tường 3000 = 11000.
    # Qua cửa y=1000: (1000,3000)->(1000,1000)=2000, ->(7000,1000)=6000: tổng 8000, không phạt. Chọn cửa.
    plan = _two_rooms_one_door()
    g = G.build_graph(plan, anchors=[("F1", (1000, 3000)), ("F1", (7000, 1000))])
    path = g.route(("F1", 1000.0, 3000.0), ("F1", 7000.0, 1000.0))
    assert path is not None
    assert ("F1", 4000.0, 1000.0) in path
    assert g.path_lengths(path) == (8000.0, 0.0)


def test_duong_thang_khong_qua_tuong_khi_cung_tam_cua():
    plan = _two_rooms_one_door()
    g = G.build_graph(plan, anchors=[("F1", (1000, 1000)), ("F1", (7000, 1000))])
    path = g.route(("F1", 1000.0, 1000.0), ("F1", 7000.0, 1000.0))
    assert g.path_lengths(path) == (6000.0, 0.0)


def test_hai_tang_di_qua_truc_dung():
    # TD-01 position (3000,1000), size 800x800 -> tâm (3400,1400), xuyên F1 và F2, chênh cao 3600.
    # F1: (1000,1000)->(3400,1400) = 2400 + 400 = 2800. Đứng: 3600.
    # F2: (3400,1400)->(6000,1000) = 2600 + 400 = 3000. Ngang tổng = 5800.
    rooms1 = [rect_room("K", "Kho", "kho", 0, 0, 4000, 4000)]
    rooms2 = [rect_room("P", "Phòng họp", "phong_hop", 0, 0, 8000, 4000)]
    riser = {"id": "TD-01", "kind": "gieng_ky_thuat", "position_mm": [3000, 1000], "size_mm": [800, 800],
             "through_floor_ids": ["F1", "F2"], "confidence": 0.9, "assumed_fields": []}
    plan = plan_of([
        floor("F1", "Tầng 1", 0, rooms1, [], risers=[riser]),
        floor("F2", "Tầng 2", 3600, rooms2, [], risers=[riser]),
    ])
    g = G.build_graph(plan, anchors=[("F1", (1000, 1000)), ("F2", (6000, 1000))])
    path = g.route(("F1", 1000.0, 1000.0), ("F2", 6000.0, 1000.0))
    assert path is not None
    assert path[0][0] == "F1" and path[-1][0] == "F2"
    assert g.path_lengths(path) == (5800.0, 3600.0)


def test_cau_thang_noi_hai_tang_theo_tam_va_chenh_cao():
    # Cầu thang trên F1 (6000..8000 x 0..2000), tâm (7000,1000), lên F2 cao độ 3000.
    # F1: (1000,1000)->(7000,1000)=6000. F2: (7000,1000)->(1000,1000)=6000. Đứng 3000.
    rooms1 = [rect_room("H1", "Hành lang", "hanh_lang", 0, 0, 8000, 2000)]
    rooms2 = [rect_room("H2", "Hành lang", "hanh_lang", 0, 0, 8000, 2000)]
    stair = {"id": "CT-1", "polygon": [[6000, 0], [8000, 0], [8000, 2000], [6000, 2000]],
             "direction_deg": 90, "to_floor_id": "F2", "confidence": 0.9, "assumed_fields": []}
    plan = plan_of([
        floor("F1", "Tầng 1", 0, rooms1, [], stairs=[stair]),
        floor("F2", "Tầng 2", 3000, rooms2, []),
    ])
    g = G.build_graph(plan, anchors=[("F1", (1000, 1000)), ("F2", (1000, 1000))])
    path = g.route(("F1", 1000.0, 1000.0), ("F2", 1000.0, 1000.0))
    assert path is not None
    assert g.path_lengths(path) == (12000.0, 3000.0)


def test_thiet_bi_ngoai_mat_bang_khong_co_duong():
    plan = _two_rooms_one_door()
    g = G.build_graph(plan, anchors=[("F1", (1000, 1000)), ("F1", (50000, 50000))])
    assert g.route(("F1", 1000.0, 1000.0), ("F1", 50000.0, 50000.0)) is None


def test_hai_thiet_bi_cung_goc_rack_ra_hai_duong_rieng():
    plan = _two_rooms_one_door()
    g = G.build_graph(plan, anchors=[("F1", (1000, 1000)), ("F1", (7000, 1000)), ("F1", (7000, 3000))])
    p1 = g.route(("F1", 1000.0, 1000.0), ("F1", 7000.0, 1000.0))
    p2 = g.route(("F1", 1000.0, 1000.0), ("F1", 7000.0, 3000.0))
    assert p1[0] == p2[0] == ("F1", 1000.0, 1000.0)
    assert p1[-1] == ("F1", 7000.0, 1000.0)
    assert p2[-1] == ("F1", 7000.0, 3000.0)


def test_doan_thang_cat_hop_chu_nhat():
    assert G.segment_hits_rect(((0, 0), (10, 0)), (4, -1, 6, 1)) is True
    assert G.segment_hits_rect(((0, 0), (10, 0)), (4, 1, 6, 3)) is False
    assert G.segment_hits_rect(((5, 5), (5, 5)), (0, 0, 10, 10)) is True


def test_nhan_ten_phong_van_cho_duong_hop_le():
    plan = _two_rooms_one_door()
    labels = {"F1": [("Kho", (1500, 1500, 2500, 2500))]}
    g = G.build_graph(plan, anchors=[("F1", (1000, 1000)), ("F1", (7000, 1000))], label_boxes=labels)
    path = g.route(("F1", 1000.0, 1000.0), ("F1", 7000.0, 1000.0))
    assert g.path_lengths(path) == (6000.0, 0.0)
