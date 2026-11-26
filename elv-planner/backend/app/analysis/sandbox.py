"""Chạy việc xử lý file không tin cậy trong tiến trình con có giới hạn thời gian, bộ nhớ và số lượng.

- Tiến trình con: python -I (bỏ qua PYTHON* và thư mục hiện tại), chỉ nhận vài biến môi trường, không có khóa.
- Thư mục làm việc: thư mục tạm riêng (không phải thư mục backend).
- Thời gian, bộ nhớ, cây tiến trình: xem procs.py (Job Object trên Windows, RLIMIT và killpg trên POSIX).
- Đồng thời: tối đa worker_max_concurrent tiến trình trên toàn máy chủ, vượt thì trả 429.
- Kết quả: JSON trên stdout, luôn có khóa "ok". Thông báo lỗi do worker viết tiếng Việt.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import threading

from app.analysis.procs import run_limited
from app.errors import AppError
from app.settings import PROJECT_ROOT, get_settings

BACKEND_DIR = PROJECT_ROOT / "backend"
# Chỉ các biến cần để Python và ezdxf khởi động (đường dẫn tạm, thư mục người dùng). Không có khóa.
WORKER_MAX_PROCESSES = 2
KEEP_ENV = ("SYSTEMROOT", "PATH", "TEMP", "TMP", "HOME", "USERPROFILE", "HOMEDRIVE", "HOMEPATH")

_slots_lock = threading.Lock()
_slots: threading.BoundedSemaphore | None = None


def worker_slots() -> threading.BoundedSemaphore:
    """Số chỗ đồng thời cho tiến trình xử lý file, dùng chung với chuyển DWG."""
    global _slots
    with _slots_lock:
        if _slots is None:
            _slots = threading.BoundedSemaphore(get_settings().worker_max_concurrent)
        return _slots


def reset_worker_slots() -> None:
    """Dùng trong kiểm thử: tạo lại bộ đếm theo cấu hình hiện tại."""
    global _slots
    with _slots_lock:
        _slots = None


def minimal_env() -> dict[str, str]:
    return {key: os.environ[key] for key in KEEP_ENV if key in os.environ}


def run_worker(task: str, args: list[str], timeout: int | None = None) -> dict:
    """Chạy một tác vụ worker. Trả về dict kết quả (đã có "ok": True). Lỗi thì ném AppError 422."""
    settings = get_settings()
    limit = timeout or settings.worker_timeout_s
    code = (
        "import sys; sys.path.insert(0, " + repr(str(BACKEND_DIR)) + "); "
        "from app.analysis.worker import main; raise SystemExit(main(sys.argv[1:]))"
    )
    cmd = [sys.executable, "-I", "-c", code, task, *args]
    with tempfile.TemporaryDirectory(prefix="elv-worker-") as work:
        outcome = run_limited(
            cmd,
            env=minimal_env(),
            cwd=work,
            timeout=limit,
            memory_bytes=settings.worker_memory_mb * 1024 * 1024,
            # 2 = tiến trình worker + trình khởi chạy của venv trên Windows (python.exe là launcher).
            max_processes=WORKER_MAX_PROCESSES,
            slots=worker_slots(),
        )
    if outcome.timed_out:
        raise AppError(
            422, f"Xử lý file quá lâu (vượt {limit} giây). File có thể quá phức tạp, hãy thử file nhỏ hơn."
        )

    raw = outcome.stdout.decode("utf-8", "replace").strip()
    try:
        data = json.loads(raw) if raw else {}
    except json.JSONDecodeError:
        data = {}
    if not isinstance(data, dict) or not data.get("ok"):
        message = data.get("error") if isinstance(data, dict) else None
        raise AppError(422, message or "Không xử lý được file này. File có thể bị hỏng.")
    return data
