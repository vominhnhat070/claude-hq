"""Chuyển DWG sang DXF bằng công cụ bên ngoài: ODA File Converter (ODA_CONVERTER_PATH) hoặc dwg2dxf.

Gia cố:
- Mặc định TẮT ở production (DWG_CONVERSION_ENABLED để bật rõ ràng). Ở test/development mặc định bật.
- Tiến trình chuyển chạy với môi trường tối thiểu (không có khóa, SECRET_KEY, DATABASE_URL), thư mục làm việc
  là thư mục tạm riêng, giới hạn bộ nhớ (CONVERTER_MEMORY_MB), thời gian (WORKER_TIMEOUT_S), số tiến trình,
  và dùng chung số chỗ đồng thời với worker. Hết giờ thì diệt cả cây tiến trình.
- Kết quả ghi qua file tạm rồi đổi tên, nên không để lại file DXF dở dang.

Không có công cụ, hoặc công cụ đang tắt, thì báo lỗi 422 tiếng Việt, hướng dẫn cài. Không giả vờ chuyển được.
"""

from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path

from app.analysis.procs import run_limited
from app.analysis.sandbox import minimal_env, worker_slots
from app.errors import AppError
from app.settings import get_settings

DWG_HELP = (
    "Chưa có công cụ chuyển file DWG. Hãy làm một trong hai cách: "
    "(1) Cài ODA File Converter (miễn phí), rồi đặt đường dẫn tệp thực thi vào biến ODA_CONVERTER_PATH "
    "trong file .env. "
    "(2) Cài LibreDWG và bảo đảm lệnh dwg2dxf có trên PATH. "
    "Hoặc mở bản vẽ trong AutoCAD, xuất (Save As) sang DXF rồi tải file DXF lên."
)
DWG_DISABLED = (
    "Máy chủ này chưa bật chuyển file DWG. Hãy xuất bản vẽ sang DXF từ AutoCAD (Save As > DXF) rồi tải lên."
)
CONVERT_FAILED = "Không chuyển được file DWG sang DXF. Hãy thử xuất DXF từ AutoCAD rồi tải lại."
ODA_VERSION = "ACAD2018"
MAX_CONVERTER_PROCESSES = 16  # ODA có thể tạo tiến trình phụ; giới hạn để không bùng nổ


def dwg_enabled() -> bool:
    """DWG bật khi cấu hình nói rõ, hoặc (không cấu hình) khi không phải production."""
    settings = get_settings()
    if settings.dwg_conversion_enabled is not None:
        return bool(settings.dwg_conversion_enabled)
    return settings.env != "production"


def find_converter() -> tuple[str, str] | None:
    """(tên công cụ, đường dẫn) hoặc None nếu không có công cụ nào."""
    configured = get_settings().oda_converter_path.strip()
    if configured and Path(configured).is_file():
        return "oda", configured
    dwg2dxf = shutil.which("dwg2dxf")
    if dwg2dxf:
        return "dwg2dxf", dwg2dxf
    return None


def convert_dwg_to_dxf(src: Path, dst: Path, timeout: int | None = None) -> None:
    """Chuyển src (.dwg) thành dst (.dxf). Ném AppError 422 nếu bị tắt, không có công cụ hoặc chuyển lỗi."""
    if not dwg_enabled():
        raise AppError(422, DWG_DISABLED)
    found = find_converter()
    if found is None:
        raise AppError(422, DWG_HELP)
    tool, exe = found
    limit = timeout or get_settings().worker_timeout_s
    with tempfile.TemporaryDirectory(prefix="elv-dwg-") as work:
        work_path = Path(work)
        staged = work_path / "ket-qua.dxf"
        if tool == "dwg2dxf":
            src_copy = work_path / "dau-vao.dwg"
            shutil.copyfile(src, src_copy)
            _run([exe, "-o", str(staged), str(src_copy)], limit, cwd=work_path)
            if not staged.is_file():
                raise AppError(422, CONVERT_FAILED)
        else:
            in_dir = work_path / "in"
            out_dir = work_path / "out"
            in_dir.mkdir()
            out_dir.mkdir()
            shutil.copyfile(src, in_dir / "entree.dwg")
            _run([exe, str(in_dir), str(out_dir), ODA_VERSION, "DXF", "0", "1"], limit, cwd=work_path)
            produced = next(out_dir.glob("*.dxf"), None)
            if produced is None:
                raise AppError(422, CONVERT_FAILED)
            shutil.copyfile(produced, staged)
        _publish(staged, dst)


def _publish(staged: Path, dst: Path) -> None:
    """Ghi dst bằng file tạm cạnh dst rồi đổi tên: không bao giờ để DXF dở dang."""
    tmp = dst.with_name(dst.name + ".part")
    try:
        shutil.copyfile(staged, tmp)
        os.replace(tmp, dst)
    finally:
        tmp.unlink(missing_ok=True)


def _run(cmd: list[str], timeout: int, cwd: Path) -> None:
    settings = get_settings()
    outcome = run_limited(
        cmd,
        env=minimal_env(),
        cwd=str(cwd),
        timeout=timeout,
        memory_bytes=settings.converter_memory_mb * 1024 * 1024,
        max_processes=MAX_CONVERTER_PROCESSES,
        slots=worker_slots(),
    )
    if outcome.timed_out:
        raise AppError(422, f"Chuyển DWG quá lâu (vượt {timeout} giây). Hãy thử file nhỏ hơn.")
    if outcome.returncode != 0:
        raise AppError(422, CONVERT_FAILED)
