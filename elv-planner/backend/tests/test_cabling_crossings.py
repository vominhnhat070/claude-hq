"""Hồi quy giao cắt tuyến-tuyến, đè nhãn và chiều dài trên hai mẫu (nhà ở, showroom). Tất định.

Chuẩn đo trước khi sửa thuật toán làn (giai đoạn D, `count_crossings`, đã kiểm lại):
- nhà ở: 44 giao cắt, 5 lần đè nhãn trên 4 tuyến, tổng 189,8 m, tuyến dài nhất 22,1 m.
- showroom: 193 giao cắt, 3 lần đè nhãn trên 3 tuyến, tổng 568,1 m, tuyến dài nhất 31,6 m.

Sau khi đổi thuật toán làn (xếp theo thứ tự DFS của cây từ rack, co khoảng cách làn theo đoạn ngắn,
đoạn đứng xếp như đi thẳng, lề định tuyến quanh nhãn 150 mm):
- nhà ở: 8 giao cắt (giảm 82%), 3 lần đè nhãn trên 3 tuyến, tổng 192,8 m.
- showroom: 50 giao cắt (giảm 74%), 3 lần đè nhãn trên 3 tuyến, tổng 526,3 m.

Ngưỡng hồi quy = kết quả đạt được + biên nhỏ, và không vượt 30% chuẩn cũ (44 x 0,3 = 13,2; 193 x 0,3 = 57,9).
"""

from __future__ import annotations

import copy

from app.cabling import service as S
from app.design.proposal import build_proposal
from tests.helpers import FORM_INPUTS, load_sample_plan

# Chuẩn cũ (đo trước khi sửa).
BASE_CROSSINGS = {"nha-o-1-tang.plan.json": 44, "showroom-2-tang.plan.json": 193}
BASE_LABEL_HITS = {"nha-o-1-tang.plan.json": 5, "showroom-2-tang.plan.json": 3}
BASE_TOTAL_M = {"nha-o-1-tang.plan.json": 189.8, "showroom-2-tang.plan.json": 568.1}

# Ngưỡng hồi quy: kết quả đạt được + biên, không vượt 30% chuẩn cũ.
MAX_CROSSINGS = {"nha-o-1-tang.plan.json": 10, "showroom-2-tang.plan.json": 55}
# Đè nhãn không được nhiều hơn chuẩn cũ.
MAX_LABEL_HITS = BASE_LABEL_HITS
# Tổng chiều dài không tăng quá 5% so với chuẩn cũ.
MAX_TOTAL_M = {k: v * 1.05 for k, v in BASE_TOTAL_M.items()}


def _run(name: str) -> dict:
    plan = load_sample_plan(name)
    proposal = build_proposal(plan, copy.deepcopy(FORM_INPUTS))
    design = {"schema_version": "1.0", "plan_ref": plan["project"]["id"],
              "form_inputs": copy.deepcopy(FORM_INPUTS), "devices": proposal["devices"],
              "cable_runs": [], "bins": []}
    return S.compute_cabling(plan, design, FORM_INPUTS)


def _crossings(out: dict) -> int:
    # Mỗi cặp giao cắt được cộng vào hai tuyến, nên tổng chia 2.
    return sum(r["crossings"] for r in out["runs"]) // 2


def _label_hits(out: dict) -> int:
    return sum(len(r["label_hits"]) for r in out["runs"])


def _reachable_total_m(out: dict) -> float:
    return sum(r["total_m"] for r in out["runs"] if r["tia_status"] != "khong_co_duong")


def test_nha_o_giao_cat_khong_vuot_nguong_va_dat_70_phan_tram():
    name = "nha-o-1-tang.plan.json"
    out = _run(name)
    assert _crossings(out) <= MAX_CROSSINGS[name]
    assert _crossings(out) <= BASE_CROSSINGS[name] * 0.3


def test_showroom_giao_cat_khong_vuot_nguong_va_dat_70_phan_tram():
    name = "showroom-2-tang.plan.json"
    out = _run(name)
    assert _crossings(out) <= MAX_CROSSINGS[name]
    assert _crossings(out) <= BASE_CROSSINGS[name] * 0.3


def test_lan_khong_de_nhan_nhieu_hon_chuan_cu():
    for name in BASE_LABEL_HITS:
        assert _label_hits(_run(name)) <= MAX_LABEL_HITS[name], name


def test_tong_cap_khong_tang_qua_5_phan_tram():
    for name in BASE_TOTAL_M:
        assert _reachable_total_m(_run(name)) <= MAX_TOTAL_M[name], name


def test_tuyen_khong_vuot_80_m_tren_hai_mau():
    for name in BASE_TOTAL_M:
        out = _run(name)
        assert all(r["total_m"] < 80 for r in out["runs"] if r["tia_status"] != "khong_co_duong"), name


def test_ket_qua_tat_dinh_hai_lan_chay_giong_nhau():
    for name in BASE_TOTAL_M:
        a = _run(name)
        b = _run(name)
        assert [(r["id"], r["polyline"], r["crossings"], r["label_hits"]) for r in a["runs"]] == \
            [(r["id"], r["polyline"], r["crossings"], r["label_hits"]) for r in b["runs"]]
