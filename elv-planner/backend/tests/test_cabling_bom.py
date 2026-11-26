"""Vật tư (cabling/bom.py): NVR, ổ cứng, PoE, switch, tủ rack, RJ45, dây nhảy, ống, kẹp, hộp nối, ruột gà."""

from __future__ import annotations

import pytest

from app.cabling import bom as B


def test_nvr_3_camera_thi_4_kenh():
    # 3 x 1,2 = 3,6 -> làm tròn lên bậc 4.
    out = B.nvr_channels(3)
    assert out["needed"] == 4 and out["units"] == 1 and out["channels_per_unit"] == 4


def test_nvr_5_camera_thi_8_kenh():
    assert B.nvr_channels(5)["channels_per_unit"] == 8  # 6 -> 8


def test_nvr_13_camera_thi_16_kenh():
    assert B.nvr_channels(13)["channels_per_unit"] == 16  # 15,6 -> 16


def test_nvr_vuot_32_kenh_dung_nhieu_dau():
    # 27 x 1,2 = 32,4 -> 33 > 32: 2 đầu NVR 32 kênh, tổng 64.
    out = B.nvr_channels(27)
    assert out["units"] == 2 and out["channels_per_unit"] == 32 and out["total_channels"] == 64


def test_o_cung_10_camera_30_ngay():
    # 10 x 4 Mbps x 86400 s x 30 / 8 / 1e6 = 12,96 TB thập phân. TiB = 12,96 x 0,9095.
    out = B.storage(cameras=10, days=30, bitrate_mbps=4)
    assert out["tb"] == pytest.approx(12.96)
    assert out["tib"] == pytest.approx(12.96 * 0.9095, abs=1e-4)
    assert out["disk_count"] * out["disk_tb"] >= 12.96
    assert out["disk_count"] <= 8


def test_poe_tong_w_va_du_phong_20_pct():
    # 3 x 12 W + 2 x 15 W + 1 x 15 W = 81 W. x1,2 = 97,2 W.
    out = B.poe({"camera_dome": 3, "camera_body": 2, "ap": 1})
    assert out["watts"] == pytest.approx(81)
    assert out["watts_with_spare"] == pytest.approx(97.2)


def test_switch_6_thiet_bi_16_cong():
    # (6 + 1 uplink) x 1,2 = 8,4 -> 9 -> cỡ 16.
    sw = B.switch_plan(6)
    assert (sw["count"], sw["ports_each"]) == (1, 16)


def test_switch_20_thiet_bi_48_cong():
    # (20 + 1) x 1,2 = 25,2 -> 26 -> cỡ 48 (24 không đủ).
    sw = B.switch_plan(20)
    assert (sw["count"], sw["ports_each"]) == (1, 48)


def test_switch_vuot_48_cong_dung_nhieu_switch():
    # (60 + 1) x 1,2 = 73,2 -> 74 cổng: 2 switch 48 cổng.
    sw = B.switch_plan(60)
    assert (sw["count"], sw["ports_each"]) == (2, 48)


def test_rj45_va_day_nhay():
    # 10 tuyến: 10 x 2 x 1,2 = 24 đầu. 3 tuyến: 3 x 2 x 1,2 = 7,2 -> 8 đầu.
    assert B.rj45_count(10) == 24
    assert B.rj45_count(3) == 8
    assert B.patch_cord_count(10) == 10  # mặc định 1 dây mỗi tuyến (phía rack)


def test_ong_pvc_kep_va_hop_noi_theo_chieu_dai():
    # 10 m đi ống, hao hụt 10%: 11 m / 2,9 = 3,79 -> 4 cây. Kẹp 10 / 0,8 = 12,5 -> 13. Hộp nối 10 / 30 -> 1.
    out = B.conduit_materials(10.0, waste_pct=10)
    assert out["pipes"] == 4
    assert out["clips"] == 13
    assert out["junction_boxes"] == 1


def test_tu_rack_chon_co_nho_nhat_du_u():
    # 1 NVR (2U) + 1 switch (1U) + patch panel ceil(10/24)=1 (1U) + nguồn (1U) + dự phòng (2U) = 7U -> 9U.
    out = B.rack_size(nvr_units=1, switches=1, runs=10)
    assert out["used_u"] == 7
    assert out["cabinet_u"] == 9


def test_tu_rack_qua_42u_bao_khong_co_co():
    assert B.rack_size(nvr_units=30, switches=5, runs=500)["cabinet_u"] is None


def test_ruot_ga_theo_so_camera_ngoai_troi():
    assert B.corrugated_m(2) == 10.0
    assert B.corrugated_m(0) == 0.0


def test_bang_vat_tu_co_du_truong_va_ma():
    out = B.build_bom(
        counts={"camera_dome": 8, "camera_body": 2, "ap": 2}, outdoor_cameras=2, runs=12,
        conduit_m=30.0, bins_count=1, bin_length_m=305.0, days=30, bitrate_mbps=4, waste_pct=10,
    )
    items = out["items"]
    assert items
    for it in items:
        for key in ("group", "code", "name", "unit", "qty", "formula", "assumed"):
            assert key in it, (key, it)
        assert it["unit"]
        assert isinstance(it["assumed"], bool)
    codes = {it["code"] for it in items}
    assert {"NVR", "HDD", "SW-POE", "RACK", "CAT6", "RJ45", "PATCH", "PVC", "CLIP", "JBOX", "RUOT-GA"} <= codes
    nvr = next(it for it in items if it["code"] == "NVR")
    assert nvr["qty"] == 1  # 10 camera x 1,2 = 12 -> 16 kênh, 1 đầu NVR
    assert out["nvr"]["channels_per_unit"] == 16
