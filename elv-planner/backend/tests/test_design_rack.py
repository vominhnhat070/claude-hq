"""Rack: ước lượng chiều dài dây giữa các tầng qua trục đứng (design/rack.py)."""

from __future__ import annotations



def test_route_length_truc_dung_vi_tri_rieng_tung_tang():
    """Hai tầng vẽ cạnh nhau (lệch 42000 theo x): đường dây đi qua tâm trục của TỪNG tầng, không cùng tọa độ."""
    from app.design.context import floors_of
    from app.design.rack import route_length_mm
    from tests.design_fixtures import floor, plan_of, rect_room

    def level(fid, elev, dx):
        riser = {"id": "TD-01", "kind": "gieng_ky_thuat", "position_mm": [dx + 2600, 1600], "size_mm": [800, 800],
                 "through_floor_ids": ["F1", "F2"], "confidence": 0.9, "assumed_fields": []}
        return floor(fid, fid, elev, [rect_room(f"R-{fid}", "Phòng", "kho", dx, 0, dx + 6000, 4000)], [],
                     risers=[riser])
    floors = floors_of(plan_of([level("F1", 0, 0), level("F2", 3600, 42000)]))
    # F1 (1000,2000) -> tâm trục (3000,2000): 2000. F2 tâm trục (45000,2000) -> (44000,2000): 1000. Cộng chênh sàn 3600.
    assert route_length_mm("F1", (1000, 2000), "F2", (44000, 2000), floors) == 2000 + 1000 + 3600
