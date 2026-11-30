"""Tác vụ chạy trong tiến trình con (xem sandbox.py). Mỗi tác vụ in đúng một dòng JSON ra stdout.

Tác vụ:
  dxf-prepare <file> <png_xem_truoc> <so_thuc_the_toi_da>   kiểm tra DXF, vẽ ảnh xem trước
  dxf-plan    <file> <so_thuc_the_toi_da> [tuong.json]       đọc DXF thành mặt bằng (tệp tường AutoCAD tùy chọn)
  image-prepare <file> <png_xem_truoc> <toi_da_diem_anh> <px_xem_truoc>
  image-tiles <file> <thu_muc_ra> <toi_da_diem_anh> <canh_toi_da> <so_o_toi_da>
                                                              giải mã ảnh, cắt ô cho AI (ghi tile-N.png)
  pdf-prepare <file> <png_xem_truoc> <so_trang_toi_da>
  pdf-page    <file> <so_trang_1_based> <png_ra> <px_toi_da>

Không import settings ở đây (tiến trình con không cần khóa API hay cấu hình).
"""

from __future__ import annotations

import json
import sys
import traceback
from pathlib import Path

PREVIEW_PX = 1600
PDF_MAX_RENDER_SCALE = 1.5


def _emit(payload: dict) -> int:
    sys.stdout.write(json.dumps(payload, ensure_ascii=True))
    sys.stdout.write("\n")
    return 0 if payload.get("ok") else 1


def _fail(message: str) -> dict:
    return {"ok": False, "error": message}


def _dxf_segments(path: Path, max_entities: int):
    """Đếm thực thể bằng iterator, dừng ngay khi vượt ngưỡng (không dựng danh sách khổng lồ)."""
    import ezdxf
    from ezdxf import recover

    recovered = False
    try:
        doc = ezdxf.readfile(str(path))
    except Exception:  # noqa: BLE001
        recovered = True
        try:
            doc, _ = recover.readfile(str(path))
        except Exception as exc:  # noqa: BLE001
            raise ValueError(
                "Không đọc được file DXF. File có thể bị hỏng hoặc không phải DXF dạng văn bản (ASCII)."
            ) from exc
    entities = []
    for entity in doc.modelspace():
        entities.append(entity)
        if len(entities) > max_entities:
            raise ValueError(f"Bản vẽ có quá nhiều thực thể (tối đa {max_entities:,}).")
    if recovered and not entities:
        raise ValueError(
            "File DXF có lỗi cấu trúc và không đọc được thực thể nào. Hãy xuất lại file DXF từ AutoCAD."
        )
    segments: list[tuple[tuple[float, float], tuple[float, float]]] = []
    for e in entities:
        kind = e.dxftype()
        if kind == "LINE":
            segments.append(((e.dxf.start[0], e.dxf.start[1]), (e.dxf.end[0], e.dxf.end[1])))
        elif kind == "LWPOLYLINE":
            pts = [(x, y) for x, y, *_ in e.get_points(format="xyseb")]
            segments.extend(zip(pts, pts[1:]))
            if e.closed and len(pts) > 2:
                segments.append((pts[-1], pts[0]))
    return len(entities), segments


def _task_dxf_prepare(path: Path, out: Path, max_entities: int) -> dict:
    from PIL import Image, ImageDraw

    count, segments = _dxf_segments(path, max_entities)
    if not segments:
        return {"ok": True, "entities": count, "preview": False}
    xs = [p[0] for seg in segments for p in seg]
    ys = [p[1] for seg in segments for p in seg]
    x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
    span = max(x1 - x0, y1 - y0, 1.0)
    scale = (PREVIEW_PX - 40) / span
    width = int((x1 - x0) * scale) + 40
    height = int((y1 - y0) * scale) + 40
    img = Image.new("RGB", (max(width, 80), max(height, 80)), (255, 255, 255))
    draw = ImageDraw.Draw(img)

    def map_pt(p):
        return (20 + (p[0] - x0) * scale, img.height - 20 - (p[1] - y0) * scale)

    for a, b in segments:
        draw.line([map_pt(a), map_pt(b)], fill=(60, 60, 60), width=1)
    img.save(out, format="PNG")
    return {"ok": True, "entities": count, "preview": True}


MAX_WALL_BOXES_BYTES = 2 * 1024 * 1024  # tệp khung tường đọc từ AutoCAD: vài trăm khung, nhỏ hơn nhiều mức này


def _load_wall_boxes(path: Path | None) -> list | None:
    """Đọc tệp JSON khung tường {"walls": [[x0, y0, x1, y1], ...]}. Tệp hỏng hoặc quá lớn thì ném ValueError."""
    if path is None:
        return None
    try:
        if path.stat().st_size > MAX_WALL_BOXES_BYTES:
            raise ValueError("Tệp tường lấy từ AutoCAD quá lớn.")
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        raise ValueError("Không đọc được tệp tường lấy từ AutoCAD.") from None
    boxes = data.get("walls") if isinstance(data, dict) else None
    if not isinstance(boxes, list):
        raise ValueError("Tệp tường lấy từ AutoCAD phải có dạng {\"walls\": [[x0, y0, x1, y1], ...]}.")
    return boxes


def _task_dxf_plan(path: Path, max_entities: int, boxes_path: Path | None = None) -> dict:
    from app.analysis.dxf_reader import DxfError, analyze_dxf

    wall_boxes = _load_wall_boxes(boxes_path)
    try:
        result = analyze_dxf(path, max_entities=max_entities, wall_boxes=wall_boxes)
    except DxfError as exc:
        return _fail(str(exc))
    return {"ok": True, "result": result}


def _task_image_prepare(path: Path, out: Path, max_pixels: int, preview_px: int) -> dict:
    from PIL import Image

    Image.MAX_IMAGE_PIXELS = max_pixels * 2  # ngưỡng cứng của Pillow; ta kiểm tra ngưỡng mềm bên dưới
    try:
        with Image.open(path) as probe:
            width, height = probe.size
            if width * height > max_pixels:
                return _fail("Ảnh quá lớn về số điểm ảnh. Hãy xuất ảnh với độ phân giải thấp hơn.")
            probe.verify()
        with Image.open(path) as img:
            img.load()
            preview = img.convert("RGB")
            preview.thumbnail((preview_px, preview_px))
            preview.save(out, format="PNG")
    except Image.DecompressionBombError:
        return _fail("Ảnh quá lớn về số điểm ảnh. Hãy xuất ảnh với độ phân giải thấp hơn.")
    except Exception:  # noqa: BLE001 - ảnh hỏng hoặc không đọc được
        return _fail("Không đọc được ảnh. File có thể bị hỏng.")
    return {"ok": True, "width": width, "height": height}


def _task_image_tiles(path: Path, out_dir: Path, max_pixels: int, max_side: int, max_calls: int) -> dict:
    """Giải mã ảnh TRONG tiến trình con, rồi ghi các ô cắt thành PNG. Tiến trình chính không mở ảnh gốc."""
    from PIL import Image

    from app.analysis.vision import tile_specs

    Image.MAX_IMAGE_PIXELS = max_pixels * 2
    try:
        with Image.open(path) as probe:
            width, height = probe.size
            if width * height > max_pixels:
                return _fail("Ảnh quá lớn về số điểm ảnh. Hãy xuất ảnh với độ phân giải thấp hơn.")
        with Image.open(path) as img:
            image = img.convert("RGB")
    except Image.DecompressionBombError:
        return _fail("Ảnh quá lớn về số điểm ảnh. Hãy xuất ảnh với độ phân giải thấp hơn.")
    except Exception:  # noqa: BLE001
        return _fail("Không đọc được ảnh. File có thể bị hỏng.")

    tiles = []
    for index, spec in enumerate(tile_specs(width, height, max_side, max_calls)):
        if spec.overview:
            piece = image.copy()
            piece.thumbnail((max_side, max_side))
            scale = width / piece.width
        else:
            piece = image.crop(spec.box)
            scale = 1.0
        name = f"tile-{index}.png"
        piece.save(out_dir / name, format="PNG")
        tiles.append({"file": name, "box": list(spec.box), "scale": scale, "overview": spec.overview})
    return {"ok": True, "width": width, "height": height, "tiles": tiles}


def _open_pdf(path: Path):
    import pypdfium2 as pdfium

    try:
        return pdfium.PdfDocument(str(path))
    except Exception:  # noqa: BLE001
        raise ValueError("Không đọc được PDF. File có thể bị hỏng hoặc có mật khẩu.") from None


def _task_pdf_prepare(path: Path, out: Path, max_pages: int) -> dict:
    try:
        pdf = _open_pdf(path)
    except ValueError as exc:
        return _fail(str(exc))
    pages = len(pdf)
    if pages < 1:
        return _fail("PDF không có trang nào.")
    if pages > max_pages:
        return _fail(f"PDF có {pages} trang, tối đa {max_pages} trang.")
    page = pdf[0]
    w_pt, h_pt = page.get_size()
    # Không phóng to quá mức: trang lớn được render đúng cỡ xem trước, không tạo bitmap khổng lồ rồi thu nhỏ.
    scale = min(PDF_MAX_RENDER_SCALE, PREVIEW_PX / max(w_pt, h_pt, 1.0))
    bitmap = page.render(scale=scale).to_pil().convert("RGB")
    bitmap.thumbnail((PREVIEW_PX, PREVIEW_PX))
    bitmap.save(out, format="PNG")
    return {"ok": True, "pages": pages}


def _task_pdf_page(path: Path, page_no: int, out: Path, max_px: int) -> dict:
    try:
        pdf = _open_pdf(path)
    except ValueError as exc:
        return _fail(str(exc))
    if not 1 <= page_no <= len(pdf):
        return _fail("Số trang không hợp lệ.")
    page = pdf[page_no - 1]
    w_pt, h_pt = page.get_size()
    scale = max_px / max(w_pt, h_pt, 1.0)
    scale = min(scale, 4.0)
    bitmap = page.render(scale=scale).to_pil().convert("RGB")
    bitmap.save(out, format="PNG")
    return {"ok": True, "width": bitmap.width, "height": bitmap.height}


def main(argv: list[str]) -> int:
    if not argv:
        return _emit(_fail("Thiếu tác vụ."))
    task, args = argv[0], argv[1:]
    try:
        if task == "dxf-prepare":
            return _emit(_task_dxf_prepare(Path(args[0]), Path(args[1]), int(args[2])))
        if task == "dxf-plan":
            boxes_path = Path(args[2]) if len(args) > 2 else None
            return _emit(_task_dxf_plan(Path(args[0]), int(args[1]), boxes_path))
        if task == "image-prepare":
            return _emit(_task_image_prepare(Path(args[0]), Path(args[1]), int(args[2]), int(args[3])))
        if task == "image-tiles":
            return _emit(_task_image_tiles(Path(args[0]), Path(args[1]), int(args[2]), int(args[3]),
                                           int(args[4])))
        if task == "pdf-prepare":
            return _emit(_task_pdf_prepare(Path(args[0]), Path(args[1]), int(args[2])))
        if task == "pdf-page":
            return _emit(_task_pdf_page(Path(args[0]), int(args[1]), Path(args[2]), int(args[3])))
        return _emit(_fail("Tác vụ không được hỗ trợ."))
    except ValueError as exc:  # thông báo do worker tự viết bằng tiếng Việt
        return _emit(_fail(str(exc)))
    except Exception:  # noqa: BLE001 - không đưa chi tiết kỹ thuật ra ngoài
        traceback.print_exc(file=sys.stderr)  # chỉ stderr của tiến trình con, không trả cho người dùng
        return _emit(_fail("Không xử lý được file này. File có thể bị hỏng hoặc quá phức tạp."))
