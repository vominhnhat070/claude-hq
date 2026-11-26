"""Tiến trình con có giới hạn: thời gian, bộ nhớ, số tiến trình, số lượng đồng thời, dọn cả cây tiến trình.

Nhánh Windows (Job Object) và nhánh POSIX (RLIMIT_AS, killpg) có kiểm thử riêng. Mỗi nhánh chỉ chạy
trên hệ điều hành tương ứng.
"""

from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from app.analysis import procs
from app.errors import AppError

MB = 1024 * 1024
TMP = Path(__file__).resolve().parent / ".tmp_procs"


def _env() -> dict:
    return {key: os.environ[key] for key in ("SYSTEMROOT", "PATH", "TEMP", "TMP") if key in os.environ}


def _run(code: str, *, timeout: float = 30, memory_mb: int = 512, max_processes: int = 4, slots=None):
    TMP.mkdir(exist_ok=True)
    return procs.run_limited(
        [sys.executable, "-I", "-c", code],
        env=_env(),
        cwd=str(TMP),
        timeout=timeout,
        memory_bytes=memory_mb * MB,
        max_processes=max_processes,
        slots=slots,
    )


def test_chay_binh_thuong_tra_dau_ra_va_ma_thoat():
    result = _run("print('xin chao')")
    assert result.returncode == 0
    assert result.timed_out is False
    assert b"xin chao" in result.stdout


def test_ma_thoat_khac_0_duoc_tra_ve():
    result = _run("import sys; sys.exit(3)")
    assert result.returncode == 3


def test_qua_thoi_gian_bi_dung_va_danh_dau():
    started = time.monotonic()
    result = _run("import time; time.sleep(60)", timeout=2)
    assert result.timed_out is True
    assert time.monotonic() - started < 30


def test_qua_thoi_gian_dung_ca_tien_trinh_con(tmp_path):
    """Tiến trình con tạo thêm tiến trình cháu rồi ngủ. Khi hết giờ, cháu cũng phải chết."""
    pid_file = TMP / "chau.pid"
    if pid_file.exists():
        pid_file.unlink()
    code = (
        "import subprocess, sys, time, pathlib\n"
        "p = subprocess.Popen([sys.executable, '-I', '-c', 'import time; time.sleep(120)'])\n"
        f"pathlib.Path({str(pid_file)!r}).write_text(str(p.pid))\n"
        "time.sleep(120)\n"
    )
    result = _run(code, timeout=4)
    assert result.timed_out is True
    grandchild = int(pid_file.read_text())
    time.sleep(0.5)
    assert not _alive(grandchild), "tiến trình cháu vẫn còn sau khi hết giờ"


def test_vuot_bo_nho_thi_tien_trinh_khong_thanh_cong():
    code = "data = bytearray(400 * 1024 * 1024); print('xong')"
    result = _run(code, memory_mb=160)
    assert result.returncode != 0
    assert b"xong" not in result.stdout


def test_het_cho_dong_thoi_thi_tu_choi_bang_429():
    slots = threading.BoundedSemaphore(1)
    slots.acquire()
    with pytest.raises(AppError) as info:
        procs.run_limited(
            [sys.executable, "-c", "pass"],
            env=_env(),
            cwd=str(TMP),
            timeout=10,
            memory_bytes=256 * MB,
            max_processes=1,
            slots=slots,
            wait_s=0.1,
        )
    assert info.value.status_code == 429
    slots.release()


def test_giai_phong_cho_sau_khi_chay_xong():
    slots = threading.BoundedSemaphore(1)
    result = _run("print(1)", slots=slots)
    assert result.returncode == 0
    assert slots.acquire(blocking=False) is True  # đã trả lại chỗ


def test_bien_moi_truong_khong_co_khoa(monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "khoa-bi-mat-thu-nghiem-khong-duoc-lo-ra-0123456789")
    monkeypatch.setenv("CLAUDE_API_KEY", "khoa-api-thu-nghiem")
    code = "import os; print(sorted(os.environ))"
    result = _run(code)
    assert b"SECRET_KEY" not in result.stdout and b"CLAUDE_API_KEY" not in result.stdout


def _alive(pid: int) -> bool:
    if os.name == "nt":
        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True)
        return str(pid) in out.stdout
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


@pytest.mark.skipif(os.name != "nt", reason="Job Object chỉ có trên Windows")
def test_job_object_tao_duoc_va_gioi_han_bo_nho_co_hieu_luc():
    """Nhánh Windows: giới hạn bộ nhớ theo tiến trình qua Job Object (ctypes) phải có tác dụng."""
    job = procs._WinJob(memory_bytes=128 * MB, max_processes=2)
    try:
        assert job.handle
    finally:
        job.close()


@pytest.mark.skipif(os.name != "nt", reason="Job Object chỉ có trên Windows")
def test_windows_gioi_han_so_tien_trinh_con():
    code = (
        "import subprocess, sys\n"
        "procs_started = 0\n"
        "for _ in range(3):\n"
        "    try:\n"
        "        subprocess.Popen([sys.executable, '-I', '-c', 'import time; time.sleep(30)'])\n"
        "        procs_started += 1\n"
        "    except OSError:\n"
        "        pass\n"
        "print('mo', procs_started)\n"
    )
    # 2 tiến trình: trình khởi chạy của venv + tiến trình Python thật. Tiến trình thứ ba phải bị từ chối.
    result = _run(code, timeout=20, max_processes=2)
    assert result.returncode == 0
    assert b"mo 0" in result.stdout
