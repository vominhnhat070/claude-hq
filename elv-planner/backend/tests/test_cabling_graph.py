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


def _rooms_with_wall_gap(gap, with_door):
    """Hai phòng cách nhau một khe tường rộng `gap` mm (phòng dựng đến mép trong tường)."""
    rooms = [rect_room("K", "Kho", "kho", 0, 0, 4000, 4000),
             rect_room("PK", "Phòng khách", "phong_khach", 4000 + gap, 0, 8000 + gap, 4000)]
    mid = 4000 + gap / 2
    wall = {"id": "W1", "p1": [mid, 0], "p2": [mid, 4000], "thickness_mm": gap,
            "material": "gach", "confidence": 0.9, "needs_confirmation": False}
    doors = [{"id": "O1", "kind": "cua_di", "wall_id": "W1", "center_mm": [mid, 1000], "width_mm": 800,
              "role": "phu", "confidence": 0.9}] if with_door else []
    return plan_of([floor("F1", "Tầng 1", 0, rooms, [wall], openings=doors)])


def test_hai_phong_cach_khe_tuong_co_cua_van_co_duong():
    plan = _rooms_with_wall_gap(300, with_door=True)
    g = G.build_graph(plan, anchors=[("F1", (1000, 1000)), ("F1", (7300, 1000))])
    path = g.route(("F1", 1000.0, 1000.0), ("F1", 7300.0, 1000.0))
    assert path is not None
    assert g.path_lengths(path)[0] < 7000.0  # đi thẳng qua cửa, không phạt tường


def test_hai_phong_cach_khe_tuong_thieu_cua_khoan_xuyen_co_phat():
    plan = _rooms_with_wall_gap(300, with_door=False)
    g = G.build_graph(plan, anchors=[("F1", (1000, 1000)), ("F1", (7300, 1000))])
    assert g.route(("F1", 1000.0, 1000.0), ("F1", 7300.0, 1000.0)) is not None


def test_hai_phong_cach_xa_khong_noi():
    plan = _rooms_with_wall_gap(3000, with_door=False)
    g = G.build_graph(plan, anchors=[("F1", (1000, 1000)), ("F1", (10000, 1000))])
    assert g.route(("F1", 1000.0, 1000.0), ("F1", 10000.0, 1000.0)) is None


def _hai_tang_ve_canh_nhau():
    """Hai tầng cùng hình, tầng 2 vẽ lệch +42000 theo x (như bản vẽ thật vẽ các mặt bằng cạnh nhau).
    Trục đứng TD-01 khai báo ở mỗi tầng với vị trí riêng."""
    def level(fid, name, elev, dx):
        rooms = [rect_room(f"R-{fid}", "Phòng", "phong_khach", dx, 0, dx + 6000, 4000)]
        riser = {"id": "TD-01", "kind": "gieng_ky_thuat", "position_mm": [dx + 2600, 1600], "size_mm": [800, 800],
                 "through_floor_ids": ["F1", "F2"], "confidence": 0.9, "assumed_fields": []}
        return floor(fid, name, elev, rooms, rect_walls(f"W{fid}", dx, 0, dx + 6000, 4000), risers=[riser])
    return plan_of([level("F1", "Tầng 1", 0, 0), level("F2", "Tầng 2", 3600, 42000)])


def test_truc_dung_vi_tri_rieng_tung_tang_noi_hai_tang_ve_canh_nhau():
    plan = _hai_tang_ve_canh_nhau()
    src, dst = ("F2", 44000.0, 2000.0), ("F1", 1000.0, 2000.0)
    g = G.build_graph(plan, anchors=[("F2", (44000, 2000)), ("F1", (1000, 2000))])
    path = g.route(src, dst)
    assert path is not None
    horizontal, vertical = g.path_lengths(path)
    assert vertical == 3600.0
    # F2: 44000 -> tâm trục 44000+... (tâm x = 42000+3000 = 45000): 1000 + ; F1: tâm x = 3000 -> 1000 x 2
    assert horizontal == 1000.0 + 2000.0


def test_truc_dung_khai_bao_mot_lan_van_dung_cung_toa_do_nhu_cu():
    rooms1 = [rect_room("K", "Kho", "kho", 0, 0, 4000, 4000)]
    rooms2 = [rect_room("P", "Phòng họp", "phong_hop", 0, 0, 8000, 4000)]
    riser = {"id": "TD-01", "kind": "gieng_ky_thuat", "position_mm": [3000, 1000], "size_mm": [800, 800],
             "through_floor_ids": ["F1", "F2"], "confidence": 0.9, "assumed_fields": []}
    plan = plan_of([floor("F1", "Tầng 1", 0, rooms1, [], risers=[riser]),
                    floor("F2", "Tầng 2", 3600, rooms2, [])])
    g = G.build_graph(plan, anchors=[("F1", (1000, 1000)), ("F2", (6000, 1000))])
    path = g.route(("F1", 1000.0, 1000.0), ("F2", 6000.0, 1000.0))
    assert path is not None and g.path_lengths(path)[1] == 3600.0


def _phong_lon():
    return plan_of([floor("F1", "Tầng 1", 0, [rect_room("R", "Phòng", "kho", 0, 0, 10000, 6000)],
                          rect_walls("W", 0, 0, 10000, 6000))])


def _mang_vong():
    """Máng đi vòng lên trên: x=1000 (lên), y=5000 (ngang), x=9000 (xuống). Dài hơn đường thẳng nhưng được ưu tiên."""
    return [{"floor_id": "F1", "points": [[1000, 1000], [1000, 5000], [9000, 5000], [9000, 1000]]}]


def test_co_mang_thi_day_di_theo_mang_du_dai_hon_duong_thang():
    plan = _phong_lon()
    anchors = [("F1", (1000, 1000)), ("F1", (9000, 1000))]
    thang = G.build_graph(plan, anchors=anchors)
    assert thang.path_lengths(thang.route(("F1", 1000.0, 1000.0), ("F1", 9000.0, 1000.0)))[0] == 8000.0
    g = G.build_graph(plan, anchors=anchors, trays=_mang_vong())
    path = g.route(("F1", 1000.0, 1000.0), ("F1", 9000.0, 1000.0))
    assert ("F1", 1000.0, 5000.0) in path and ("F1", 9000.0, 5000.0) in path
    assert g.path_lengths(path)[0] == 4000.0 + 8000.0 + 4000.0


def test_mang_xuyen_tuong_khong_bi_phat_tuong():
    """Máng đi qua tường ngăn: dây đi dọc máng không bị phạt tường (người vẽ máng đã chọn lối đi)."""
    rooms = [rect_room("A", "A", "kho", 0, 0, 4000, 4000), rect_room("B", "B", "kho", 4200, 0, 8000, 4000)]
    wall = {"id": "W1", "p1": [4100, 0], "p2": [4100, 4000], "thickness_mm": 200, "material": "gach",
            "confidence": 0.9, "needs_confirmation": False}
    plan = plan_of([floor("F1", "Tầng 1", 0, rooms, [wall])])
    trays = [{"floor_id": "F1", "points": [[1000, 2000], [7000, 2000]]}]
    g = G.build_graph(plan, anchors=[("F1", (1000, 2000)), ("F1", (7000, 2000))], trays=trays)
    path = g.route(("F1", 1000.0, 2000.0), ("F1", 7000.0, 2000.0))
    assert path is not None and g.path_lengths(path)[0] == 6000.0


def test_mang_chia_nhanh_noi_thiet_bi_vuong_goc_vao_mang():
    """Thiết bị nối vuông góc vào chân máng gần nhất; máng chữ T tách tại điểm giao."""
    plan = _phong_lon()
    trays = [{"floor_id": "F1", "points": [[500, 3000], [9500, 3000]]},
             {"floor_id": "F1", "points": [[5000, 3000], [5000, 5500]]}]
    anchors = [("F1", (1000, 3000)), ("F1", (5300, 5000))]
    g = G.build_graph(plan, anchors=anchors, trays=trays)
    path = g.route(("F1", 1000.0, 3000.0), ("F1", 5300.0, 5000.0))
    assert path is not None
    assert ("F1", 5000.0, 3000.0) in path  # qua điểm giao máng chữ T


def test_khong_co_mang_thi_hanh_vi_cu_khong_doi():
    plan = _phong_lon()
    anchors = [("F1", (1000, 1000)), ("F1", (9000, 1000))]
    a = G.build_graph(plan, anchors=anchors, trays=None)
    b = G.build_graph(plan, anchors=anchors, trays=[])
    assert a.route(("F1", 1000.0, 1000.0), ("F1", 9000.0, 1000.0)) == b.route(("F1", 1000.0, 1000.0), ("F1", 9000.0, 1000.0))
