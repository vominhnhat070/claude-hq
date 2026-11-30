"""Đọc tường AEC từ bản vẽ đang mở trong AutoCAD trên chính máy chạy ứng dụng (chế độ kết hợp, mặc định tắt).

DXF không ghi đối tượng tường AutoCAD Architecture (AecDbWall), nên bộ đọc DXF cần khung bao của chúng từ AutoCAD.
Công cụ tools/read_autocad_walls.py làm việc này qua COM (chỉ đọc, không sửa, không lưu bản vẽ) và cần pywin32, nên
chạy bằng một Python riêng (AUTOCAD_PYTHON). Không cấu hình thì tính năng tắt và ứng dụng chạy như cũ.
"""

from __future__ import annotations

import json
import logging
import subprocess
import tempfile
from pathlib import Path

logger = logging.getLogger("app.autocad_link")

TOOL_PATH = Path(__file__).resolve().parents[3] / "tools" / "read_autocad_walls.py"
MAX_BOXES = 5000


def read_open_drawing_walls(python_exe: str, timeout_s: int) -> tuple[dict | None, str]:
    """Trả về ({"drawing": tên, "walls": [[x0, y0, x1, y1], ...]}, "") hoặc (None, lý do) khi không đọc được."""
    if not python_exe or not Path(python_exe).is_file():
        return None, "Chưa cấu hình Python có pywin32 để đọc AutoCAD (AUTOCAD_PYTHON)."
    if not TOOL_PATH.is_file():
        return None, "Không tìm thấy công cụ đọc tường AutoCAD."
    with tempfile.TemporaryDirectory(prefix="elv-acad-") as work:
        out = Path(work) / "walls.json"
        try:
            proc = subprocess.run(
                [python_exe, "-X", "utf8", str(TOOL_PATH), str(out)],
                capture_output=True, timeout=timeout_s, check=False, cwd=work,
            )
        except subprocess.TimeoutExpired:
            return None, f"AutoCAD không trả lời trong {timeout_s} giây."
        except OSError as exc:
            return None, f"Không chạy được công cụ đọc AutoCAD: {exc.__class__.__name__}."
        if proc.returncode != 0 or not out.is_file():
            logger.info("autocad read failed rc=%s stderr=%s", proc.returncode, proc.stderr[-300:])
            return None, "Không đọc được AutoCAD (chưa mở AutoCAD hoặc chưa mở bản vẽ)."
        try:
            data = json.loads(out.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            return None, "Tệp tường từ AutoCAD bị hỏng."
    walls = data.get("walls") if isinstance(data, dict) else None
    if not isinstance(walls, list) or not walls:
        return None, "Bản vẽ đang mở trong AutoCAD không có tường AutoCAD Architecture."
    if len(walls) > MAX_BOXES:
        return None, "Bản vẽ đang mở có quá nhiều khung tường."
    name = str(data.get("drawing") or "")[:200]
    return {"drawing": name, "walls": walls}, ""
