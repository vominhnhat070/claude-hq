"""Phân tích DXF bằng Claude Code (chế độ kết hợp): đánh giá chất lượng bản đọc cố định, dựng lệnh chạy,
kiểm tra kết quả Claude Code ghi ra, và chạy cả quy trình.

Không gọi Claude Code thật: dùng bản giả (một script Python ghi plan.json).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from app.analysis import claude_code as cc
from app.errors import AppError

from .helpers import ROOT

SAMPLE_PLAN = json.loads((ROOT / "samples" / "nha-o-1-tang.plan.json").read_text(encoding="utf-8"))


def _result(rooms: int, fallback: int, walls: int = 20, floors: int = 1, extra=()) -> dict:
    warnings = [{"code": "room_fallback", "message": "x", "severity": "warning", "ref": None}] * fallback
    warnings += [{"code": c, "message": "x", "severity": "warning", "ref": None} for c in extra]
    plan_floors = [{"rooms": [{}] * (rooms if i == 0 else 0), "walls": [{}] * (walls if i == 0 else 1)}
                   for i in range(floors)]
    return {"plan": {"floors": plan_floors}, "warnings": warnings}


# ---------------------------------------------------------------- đánh giá chất lượng
def test_ban_doc_tot_khong_de_xuat_claude_code():
    q = cc.quality_report(_result(rooms=8, fallback=0, walls=30))
    assert q["suggest"] is False
    assert q["reasons"] == []


def test_phong_toan_hinh_vuong_du_phong_thi_de_xuat():
    q = cc.quality_report(_result(rooms=10, fallback=9, walls=5))
    assert q["suggest"] is True
    assert any("khép" in r for r in q["reasons"])


def test_qua_nhieu_tang_thi_de_xuat():
    q = cc.quality_report(_result(rooms=8, fallback=0, walls=30, floors=5))
    assert q["suggest"] is True
    assert any("tầng" in r for r in q["reasons"])


def test_it_tuong_hon_phong_thi_de_xuat():
    q = cc.quality_report(_result(rooms=12, fallback=0, walls=3))
    assert q["suggest"] is True


def test_khong_co_phong_thi_de_xuat():
    q = cc.quality_report(_result(rooms=0, fallback=0, walls=0))
    assert q["suggest"] is True


# ---------------------------------------------------------------- dựng lệnh
def test_lenh_chay_gioi_han_quyen_va_khong_nap_cai_dat_nguoi_dung():
    cmd = cc.build_command("C:/x/claude.exe", model=None)
    assert cmd[0] == "C:/x/claude.exe"
    assert "-p" in cmd
    assert cmd[cmd.index("--output-format") + 1] == "json"
    assert cmd[cmd.index("--setting-sources") + 1] == "project"
    assert "--strict-mcp-config" in cmd
    assert "--no-session-persistence" in cmd
    allowed = cmd[cmd.index("--allowedTools") + 1]
    assert "Read" in allowed and "Write" in allowed
    assert "WebFetch" not in allowed
    denied = cmd[cmd.index("--disallowedTools") + 1]
    assert "WebFetch" in denied and "WebSearch" in denied
    assert "--bare" not in cmd  # --bare bỏ qua đăng nhập gói đăng ký


def test_moi_truong_con_khong_mang_khoa_va_mat_khau():
    env = cc.child_env({"SECRET_KEY": "s" * 40, "CLAUDE_API_KEY": "sk-x", "ELV_ADMIN_PASSWORD": "p",
                        "DATABASE_URL": "postgres://u:p@h/db", "PATH": "C:/Windows", "HOME": "C:/Users/x"})
    for key in ("SECRET_KEY", "CLAUDE_API_KEY", "ELV_ADMIN_PASSWORD", "DATABASE_URL", "ANTHROPIC_API_KEY"):
        assert key not in env
    assert "PATH" in env
    assert Path(sys.executable).parent.as_posix() in env["PATH"].replace("\\", "/")


# ---------------------------------------------------------------- kiểm tra kết quả Claude Code ghi
def test_nhan_plan_hop_le_va_danh_dau_can_xac_nhan(tmp_path):
    (tmp_path / "plan.json").write_text(json.dumps(SAMPLE_PLAN), encoding="utf-8")
    out = cc.load_result(tmp_path)
    assert out["source"] == "claude_code"
    assert out["scale"]["assumed"] is True
    for floor in out["plan"]["floors"]:
        assert all(r["needs_confirmation"] is True for r in floor["rooms"])
        assert all(w["needs_confirmation"] is True for w in floor["walls"])
    assert any(w["code"] == "claude_code_unverified" for w in out["warnings"])


def test_thieu_plan_json_bao_loi_ro_rang(tmp_path):
    with pytest.raises(AppError) as info:
        cc.load_result(tmp_path)
    assert info.value.status_code == 502
    assert "plan.json" in str(info.value.message)


def test_plan_json_hong_hoac_sai_dinh_dang_bi_tu_choi(tmp_path):
    (tmp_path / "plan.json").write_text("{khong phai json", encoding="utf-8")
    with pytest.raises(AppError):
        cc.load_result(tmp_path)
    (tmp_path / "plan.json").write_text(json.dumps({"floors": "sai"}), encoding="utf-8")
    with pytest.raises(AppError):
        cc.load_result(tmp_path)


def test_plan_khong_phong_nao_bi_tu_choi(tmp_path):
    empty = json.loads(json.dumps(SAMPLE_PLAN))
    for floor in empty["floors"]:
        floor["rooms"] = []
    (tmp_path / "plan.json").write_text(json.dumps(empty), encoding="utf-8")
    with pytest.raises(AppError) as info:
        cc.load_result(tmp_path)
    assert "phòng" in str(info.value.message)


# ---------------------------------------------------------------- chạy cả quy trình với Claude Code giả
def _fake_claude(tmp_path: Path, body: str) -> str:
    script = tmp_path / "fake_claude.py"
    script.write_text(body, encoding="utf-8")
    bat = tmp_path / ("fake_claude.cmd" if sys.platform == "win32" else "fake_claude.sh")
    if sys.platform == "win32":
        bat.write_text(f'@echo off\r\n"{sys.executable}" "{script}" %*\r\n', encoding="utf-8")
    else:
        bat.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n', encoding="utf-8")
        bat.chmod(0o755)
    return str(bat)


def test_chay_day_du_voi_claude_code_gia(tmp_path):
    plan_path = tmp_path / "ket-qua-mau.json"
    plan_path.write_text(json.dumps(SAMPLE_PLAN), encoding="utf-8")
    fake = _fake_claude(tmp_path, (
        "import sys, shutil, json\n"
        "sys.stdin.read()\n"
        f"shutil.copy(r'{plan_path}', 'plan.json')\n"
        "print(json.dumps({'type': 'result', 'is_error': False, 'result': 'xong', 'total_cost_usd': 0.0}))\n"
    ))
    dxf = tmp_path / "ban-ve.dxf"
    dxf.write_text("0\nSECTION\n2\nHEADER\n0\nENDSEC\n0\nEOF\n", encoding="utf-8")
    baseline = {"plan": SAMPLE_PLAN, "warnings": []}
    out = cc.run_claude_code(dxf, baseline, exe=fake, timeout_s=60)
    assert out["source"] == "claude_code"
    assert out["plan"]["floors"]


def test_claude_code_chay_loi_thi_bao_loi_khong_ro_ri_noi_dung(tmp_path):
    fake = _fake_claude(tmp_path, "import sys\nsys.stdin.read()\nprint('TOKEN-BI-MAT-123', file=sys.stderr)\nsys.exit(1)\n")
    dxf = tmp_path / "ban-ve.dxf"
    dxf.write_text("0\nEOF\n", encoding="utf-8")
    with pytest.raises(AppError) as info:
        cc.run_claude_code(dxf, {"plan": SAMPLE_PLAN, "warnings": []}, exe=fake, timeout_s=60)
    assert info.value.status_code == 502
    assert "TOKEN-BI-MAT-123" not in str(info.value.message)


def test_het_gio_thi_dung_tien_trinh(tmp_path):
    fake = _fake_claude(tmp_path, "import sys, time\nsys.stdin.read()\ntime.sleep(30)\n")
    dxf = tmp_path / "ban-ve.dxf"
    dxf.write_text("0\nEOF\n", encoding="utf-8")
    with pytest.raises(AppError) as info:
        cc.run_claude_code(dxf, {"plan": SAMPLE_PLAN, "warnings": []}, exe=fake, timeout_s=2)
    assert info.value.status_code == 504


def test_khong_tim_thay_claude_code_bao_huong_dan(tmp_path):
    dxf = tmp_path / "ban-ve.dxf"
    dxf.write_text("0\nEOF\n", encoding="utf-8")
    with pytest.raises(AppError) as info:
        cc.run_claude_code(dxf, {"plan": SAMPLE_PLAN, "warnings": []}, exe=str(tmp_path / "khong-co.exe"), timeout_s=5)
    assert info.value.status_code == 503
    assert "Claude Code" in str(info.value.message)


def test_chi_mot_lan_chay_tai_mot_thoi_diem(tmp_path):
    assert cc._RUN_LOCK.acquire(blocking=False)
    try:
        dxf = tmp_path / "ban-ve.dxf"
        dxf.write_text("0\nEOF\n", encoding="utf-8")
        with pytest.raises(AppError) as info:
            cc.run_claude_code(dxf, {"plan": SAMPLE_PLAN, "warnings": []}, exe="x", timeout_s=5)
        assert info.value.status_code == 429
    finally:
        cc._RUN_LOCK.release()
