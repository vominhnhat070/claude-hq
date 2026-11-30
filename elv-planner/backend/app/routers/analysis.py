"""API tải lên và nhận diện mặt bằng: upload, xem trước, analyze, kiểm tra plan.

Mọi đường dẫn file đều đi qua mã file ngẫu nhiên 32 ký tự hex và thư mục của dự án. Người dùng không
phải chủ dự án nhận 404 (không lộ sự tồn tại của file).

Lưu ý: POST /analyze KHÔNG tự lưu mặt bằng vào dự án. Kết quả trả về để giao diện xem và sửa; giao diện
lưu bằng PUT /api/projects/{id} (khóa "plan" và "analysis"). Xem DATA.md mục API nhập mặt bằng.
"""

from __future__ import annotations

import json
import math
import os
import tempfile
import time
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, File, Response, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.orm import Session

from app.analysis import autocad_link, claude_code, converters, vision
from app.analysis.converters import convert_dwg_to_dxf
from app.analysis.samples import MM_PER_PX, SAMPLE_LABELS, is_sample_file, render_sample_preview, sample_name
from app.analysis.sandbox import run_worker
from app.db import get_db
from app.db_models import Project, User
from app.deps import get_current_user
from app.errors import AppError
from app.services import ai_limits, ai_quota, analysis_store, projects as svc
from app.services.plan_check import check_plan
from app.services.upload_checks import detect_kind, is_file_id, new_file_id, sanitize_filename
from app.services.uploads import uploads_dir
from app.settings import PROJECT_ROOT, get_settings
from app.validation import validate_plan

router = APIRouter(prefix="/api", tags=["analysis"])
SAMPLES_DIR = PROJECT_ROOT / "samples"
MAX_WALL_BOXES = 5000  # số khung tường tối đa nhận kèm một lần phân tích (tầng điển hình có vài chục)
MAX_COORD_MM = 10_000_000.0  # 10 km: toạ độ vượt mức này là dữ liệu hỏng
PREVIEW_CSP = "default-src 'none'; img-src 'self'; style-src 'none'; script-src 'none'"
PREVIEW_HEADERS = {
    "Content-Security-Policy": PREVIEW_CSP,
    "X-Content-Type-Options": "nosniff",
    "Cache-Control": "private, max-age=600",
}


class AnalyzeIn(BaseModel):
    """mock: true (hoặc chuỗi cũ nha-o/showroom/auto) để chọn mô phỏng. Bản vẽ mẫu luôn là mô phỏng."""

    model_config = ConfigDict(extra="forbid")
    file_id: str = Field(min_length=1, max_length=64)
    known_scale_mm_per_px: float | None = Field(default=None, ge=0.001, le=1000)
    mock: bool | Literal["nha-o", "showroom", "auto"] | None = None
    page: int = Field(default=1, ge=1, le=5)
    # "claude_code": phân tích lại DXF bằng Claude Code trên máy này (cần CLAUDE_CODE_ENABLED).
    engine: Literal["claude_code"] | None = None
    # Khung bao tường AEC đọc từ AutoCAD (tools/read_autocad_walls.py), mm: [[x0, y0, x1, y1], ...].
    # DXF không ghi loại tường này nên phải đưa kèm. Được lưu cạnh file nên lần phân tích sau không cần gửi lại.
    wall_boxes: list[list[float]] | None = Field(default=None, max_length=MAX_WALL_BOXES)
    # true: đọc lại tường từ bản vẽ đang mở trong AutoCAD; false: không tự đọc; bỏ trống: tự đọc khi chưa có tường
    # lưu cạnh file (chỉ khi máy chủ cấu hình AUTOCAD_PYTHON).
    read_autocad: bool | None = None

    @field_validator("wall_boxes")
    @classmethod
    def _check_boxes(cls, boxes):
        for box in boxes or []:
            if len(box) != 4 or any(not math.isfinite(v) or abs(v) > MAX_COORD_MM for v in box):
                raise ValueError("Mỗi khung tường phải gồm 4 số hợp lệ (x0, y0, x1, y1) theo mm.")
        return boxes


class ValidateIn(BaseModel):
    plan: dict


def _folder(project_id: int) -> Path:
    return uploads_dir() / str(int(project_id))


def _load_meta(folder: Path, file_id: str) -> dict:
    if not is_file_id(file_id):
        raise AppError(404, "Không tìm thấy file.")
    path = folder / f"{file_id}.json"
    if not path.is_file():
        raise AppError(404, "Không tìm thấy file.")
    return json.loads(path.read_text(encoding="utf-8"))


def _cleanup(folder: Path, file_id: str) -> None:
    for path in folder.glob(f"{file_id}*"):
        path.unlink(missing_ok=True)


def _write_atomic(path: Path, data: bytes) -> None:
    """Ghi qua file tạm rồi đổi tên: tệp đích không bao giờ ở trạng thái dở dang."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def _prepare(kind: str, original: Path, folder: Path, file_id: str) -> dict:
    """Kiểm tra file trong tiến trình con và tạo ảnh xem trước. Lỗi thì ném AppError 422.

    Hàm này chặn (subprocess, chuyển DWG), nên luôn được gọi qua run_in_threadpool.
    """
    settings = get_settings()
    preview = folder / f"{file_id}.preview.png"
    if kind == "image":
        info = run_worker(
            "image-prepare",
            [str(original), str(preview), str(settings.image_max_pixels), "1600"],
        )
        return {"width": info.get("width"), "height": info.get("height")}
    if kind == "pdf":
        info = run_worker("pdf-prepare", [str(original), str(preview), "5"])
        return {"pages": info.get("pages")}
    source = original
    converted = False
    if kind == "dwg":
        source = folder / f"{file_id}.converted.dxf"
        convert_dwg_to_dxf(original, source)
        converted = True
    info = run_worker("dxf-prepare", [str(source), str(preview), str(settings.dxf_max_entities)])
    return {"converted": converted, "entities": info.get("entities")}


@router.post("/projects/{project_id}/upload", status_code=201)
async def upload_file(
    project_id: int,
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    project = svc.get_project_for_user(db, project_id, user)
    settings = get_settings()
    limit = settings.upload_max_bytes
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise AppError(413, "Tệp quá lớn. Giới hạn là %d MB." % settings.upload_max_mb)
    if not data:
        raise AppError(422, "File rỗng.")

    name = sanitize_filename(file.filename)
    kind, ext = detect_kind(name, data[:4096])
    if kind == "dwg" and not converters.dwg_enabled():
        raise AppError(422, converters.DWG_DISABLED)
    if kind == "dxf" and len(data) > settings.dxf_max_mb * 1024 * 1024:
        raise AppError(413, "File DXF quá lớn. Giới hạn là %d MB." % settings.dxf_max_mb)

    folder = _folder(project.id)
    folder.mkdir(parents=True, exist_ok=True)
    file_id = new_file_id()
    original = folder / f"{file_id}{ext}"
    try:
        _write_atomic(original, data)
        info = await run_in_threadpool(_prepare, kind, original, folder, file_id)
        meta = {
            "name": name,
            "kind": kind,
            "ext": ext,
            "size": len(data),
            "converted": bool(info.get("converted")),
            "pages": info.get("pages"),
        }
        # File meta ghi cuối cùng: có meta nghĩa là file đã sẵn sàng. Lỗi giữa chừng thì dọn sạch.
        _write_atomic(folder / f"{file_id}.json", json.dumps(meta, ensure_ascii=False).encode("utf-8"))
    except BaseException:
        _cleanup(folder, file_id)
        raise
    return {"file_id": file_id, "kind": kind, "name": name, "size": len(data)}


@router.get("/projects/{project_id}/files/{file_id}/preview")
def preview_file(
    project_id: int,
    file_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    project = svc.get_project_for_user(db, project_id, user)
    if is_sample_file(file_id):
        return Response(content=render_sample_preview(file_id), media_type="image/png", headers=PREVIEW_HEADERS)
    folder = _folder(project.id)
    _load_meta(folder, file_id)
    path = folder / f"{file_id}.preview.png"
    if not path.is_file():
        raise AppError(404, "File này chưa có ảnh xem trước.")
    return FileResponse(path, media_type="image/png", headers=PREVIEW_HEADERS)


@router.post("/projects/{project_id}/analyze")
def analyze(
    project_id: int,
    body: AnalyzeIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    project = svc.get_project_for_user(db, project_id, user)
    settings = get_settings()

    if is_sample_file(body.file_id):
        # Danh sách trắng: không cần tải lên, không đọc đường dẫn, không trừ hạn mức AI.
        try:
            result = vision.mock_result(sample_name(body.file_id), SAMPLES_DIR)
        except vision.VisionError as exc:
            raise AppError(502, str(exc)) from None
        # Ảnh xem trước của mẫu dựng ở tỉ lệ cố định, nên tỉ lệ báo ra phải đúng với ảnh đó.
        result["scale"] = {"mm_per_px": float(MM_PER_PX), "samples": 0, "spread": 0.0, "assumed": False}
        return _finish(result, db, user, project, body.file_id, SAMPLE_LABELS[body.file_id])

    folder = _folder(project.id)
    meta = _load_meta(folder, body.file_id)

    if meta["kind"] in ("dxf", "dwg"):
        source = (
            folder / f"{body.file_id}.converted.dxf" if meta.get("converted")
            else folder / f"{body.file_id}{meta['ext']}"
        )
        worker_args = [str(source), str(settings.dxf_max_entities)]
        walls_path = folder / f"{body.file_id}.walls.json"
        if body.wall_boxes is not None:
            # Gửi danh sách rỗng nghĩa là bỏ tường AutoCAD đã lưu (quay lại tường tự nhận từ nét vẽ).
            if body.wall_boxes:
                _write_atomic(walls_path, json.dumps({"walls": body.wall_boxes}).encode("utf-8"))
            else:
                walls_path.unlink(missing_ok=True)
        link_warnings: list[dict] = []
        want_read = body.read_autocad is True or (
            body.read_autocad is None and body.wall_boxes is None and not walls_path.is_file()
        )
        if want_read and settings.autocad_python:
            read, reason = autocad_link.read_open_drawing_walls(settings.autocad_python, settings.autocad_read_timeout_s)
            if read is not None:
                _write_atomic(walls_path, json.dumps({"walls": read["walls"]}).encode("utf-8"))
                link_warnings.append({
                    "code": "walls_read_from_autocad", "severity": "info", "ref": None,
                    "message": f"Đã đọc {len(read['walls'])} khung tường từ bản vẽ đang mở trong AutoCAD "
                               f"({read['drawing']}). Kiểm tra đúng là bản vẽ đã tải lên.",
                })
            else:
                link_warnings.append({"code": "autocad_walls_unavailable", "severity": "info", "ref": None,
                                      "message": f"Không lấy được tường từ AutoCAD: {reason}"})
        if walls_path.is_file():
            worker_args.append(str(walls_path))
        data = run_worker("dxf-plan", worker_args)
        result = dict(data["result"])
        result["warnings"] = [*result.get("warnings", []), *link_warnings]
        if body.engine == "claude_code":
            return _analyze_with_claude_code(db, user, project, body, source, result, meta, settings)
        if not any(floor["rooms"] for floor in result["plan"]["floors"]):
            raise AppError(422, "Không tìm thấy phòng nào trong bản vẽ")
        result["source"] = "dxf"
        quality = claude_code.quality_report(result)
        out = _finish(result, db, user, project, body.file_id, meta["name"])
        # Gợi ý nhờ Claude Code khi bản đọc cố định kém. Chỉ có ý nghĩa khi chế độ này được bật.
        out["quality"] = {**quality, "claude_code_available": bool(settings.claude_code_enabled)}
        return out

    if meta["kind"] == "pdf":
        pages = int(meta.get("pages") or 1)
        if body.page > pages:
            raise AppError(422, f"PDF chỉ có {pages} trang.")

    mock_requested = body.mock is not None and body.mock is not False
    if not settings.claude_api_key or settings.elv_mock_ai or mock_requested:
        choice = body.mock if isinstance(body.mock, str) and body.mock != "auto" else None
        sample = vision.pick_mock_sample(choice, meta["name"])
        try:
            result = vision.mock_result(sample, SAMPLES_DIR)
        except vision.VisionError as exc:
            raise AppError(502, str(exc)) from None
        return _finish(result, db, user, project, body.file_id, meta["name"])

    return _analyze_with_ai(db, user, project, body, folder, meta, settings)


def _analyze_with_claude_code(db: Session, user: User, project: Project, body: AnalyzeIn, source: Path,
                              baseline: dict, meta: dict, settings) -> dict:
    """Phân tích lại DXF bằng Claude Code trên máy này. Không trừ hạn mức AI (dùng đăng nhập Claude Code của máy)."""
    if not settings.claude_code_enabled:
        raise AppError(403, "Chế độ Claude Code đang tắt. Bật bằng CLAUDE_CODE_ENABLED=1 trên máy chạy ứng dụng.")
    result = claude_code.run_claude_code(
        source, {"plan": baseline["plan"], "warnings": baseline["warnings"]},
        exe=settings.claude_code_exe or None, timeout_s=settings.claude_code_timeout_s,
        model=settings.claude_code_model or None,
    )
    out = _finish(result, db, user, project, body.file_id, meta["name"])
    out["quality"] = {"suggest": False, "reasons": [], "claude_code_available": True}
    return out


def _analyze_with_ai(db: Session, user: User, project: Project, body: AnalyzeIn, folder: Path,
                     meta: dict, settings) -> dict:
    """Phân tích bằng AI. Hạn mức trừ theo số ô sẽ gửi; ô lỗi upstream hoặc chưa gửi được hoàn lại."""
    deadline = time.monotonic() + settings.ai_request_deadline_s
    with tempfile.TemporaryDirectory(prefix="elv-ai-") as work:
        work_path = Path(work)
        if meta["kind"] == "pdf":
            source_png = work_path / "trang.png"
            run_worker("pdf-page", [str(folder / f"{body.file_id}{meta['ext']}"), str(body.page),
                                    str(source_png), str(vision.MAX_SIDE)])
        else:
            source_png = folder / f"{body.file_id}{meta['ext']}"
        # Giải mã và cắt ô trong tiến trình con (giới hạn bộ nhớ, thời gian), không trong tiến trình API.
        info = run_worker("image-tiles", [
            str(source_png), str(work_path), str(settings.image_max_pixels),
            str(vision.MAX_SIDE), str(vision.MAX_TILE_CALLS),
        ])
        try:
            tiles = vision.load_tiles(info, work_path)
        except vision.VisionError as exc:
            raise AppError(422, str(exc)) from None
        planned = len(tiles)

        with ai_limits.ai_slot(user.id):
            day = ai_quota.today()
            usage = ai_quota.consume(db, user.id, project.id, purpose="analyze_plan",
                                     model=settings.claude_vision_model, units=planned)
            db.commit()
            client = vision.make_client(settings.claude_api_key)
            try:
                result = vision.analyze_tiles(
                    int(info["width"]), int(info["height"]), tiles, client,
                    settings.claude_vision_model, body.known_scale_mm_per_px, deadline,
                )
            except vision.VisionError as exc:
                ai_quota.refund(db, usage, planned - exc.billed, day=day)
                db.commit()
                raise AppError(502, str(exc)) from None
            except BaseException:
                ai_quota.refund(db, usage, planned, day=day)
                db.commit()
                raise
            billed = int(result.pop("billed"))
            ai_quota.refund(db, usage, planned - billed, day=day)
            db.commit()
    return _finish(result, db, user, project, body.file_id, meta["name"])


def _finish(result: dict, db: Session, user: User, project: Project, file_id: str, file_name: str) -> dict:
    """Kiểm tra plan, lưu kết quả phân tích trên dự án, trả về cho giao diện (kèm id cảnh báo)."""
    try:
        validate_plan(result["plan"])
    except AppError:
        raise AppError(422, "Không dựng được mặt bằng hợp lệ từ file này. Hãy thử file rõ hơn.") from None
    stored = analysis_store.build_stored(result, file_id, file_name)
    project.analysis_json = stored
    db.commit()
    result["warnings"] = stored["warnings"]
    result["ai_calls_remaining_today"] = ai_quota.remaining_today(db, user.id)
    return result


@router.post("/plan/validate")
def validate_plan_endpoint(
    body: ValidateIn,
    user: User = Depends(get_current_user),
) -> dict:
    return check_plan(body.plan)
