"""Bản vẽ mẫu (danh sách trắng cứng): mã file cố định -> tên mẫu trong samples/.

Không bao giờ nhận đường dẫn tự do từ người dùng. Ảnh xem trước của mẫu được dựng từ dữ liệu mặt bằng
(plan.json), không đọc file DXF, nên chạy được trong container khi samples/*.plan.json có mặt.
"""

from __future__ import annotations

import io
from functools import lru_cache

from PIL import Image, ImageDraw

SAMPLE_FILES: dict[str, str] = {
    "sample-nha-o-1-tang": "nha-o-1-tang",
    "sample-showroom-2-tang": "showroom-2-tang",
}
SAMPLE_LABELS: dict[str, str] = {
    "sample-nha-o-1-tang": "Nhà ở 1 tầng (mẫu)",
    "sample-showroom-2-tang": "Showroom 2 tầng (mẫu)",
}
MM_PER_PX = 40  # khớp tỉ lệ giả lập của máy chủ mô phỏng giao diện
WALL_RGB = (55, 65, 81)
ROOM_RGB = (230, 236, 250)
MARGIN_MM = 500


def is_sample_file(file_id: str) -> bool:
    return file_id in SAMPLE_FILES


def sample_name(file_id: str) -> str | None:
    """Tên mẫu trong samples/ hoặc None nếu mã không nằm trong danh sách trắng."""
    return SAMPLE_FILES.get(file_id)


def render_sample_preview(file_id: str) -> bytes:
    """PNG xem trước tầng 1 của mẫu. Gốc (0, 0) mm nằm ở góc trên trái ảnh, khớp với giao diện."""
    name = sample_name(file_id)
    if name is None:
        raise KeyError(file_id)
    return _render(name)


@lru_cache(maxsize=8)
def _render(name: str) -> bytes:
    from app.analysis.vision import mock_result
    from app.settings import PROJECT_ROOT

    plan = mock_result(name, PROJECT_ROOT / "samples")["plan"]
    floor = plan["floors"][0]
    points = [p for w in floor["walls"] for p in (w["p1"], w["p2"])]
    points += [p for r in floor["rooms"] for p in r["polygon"]]
    max_x = max((p[0] for p in points), default=0) + MARGIN_MM
    max_y = max((p[1] for p in points), default=0) + MARGIN_MM
    scale = MM_PER_PX  # cố định: ảnh nền trên giao diện dùng đúng tỉ lệ này
    width = max(1, int(max_x / scale))
    height = max(1, int(max_y / scale))

    img = Image.new("RGB", (width, height), (255, 255, 255))
    draw = ImageDraw.Draw(img)

    def px(p):
        return (p[0] / scale, p[1] / scale)

    for room in floor["rooms"]:
        draw.polygon([px(p) for p in room["polygon"]], fill=ROOM_RGB)
    for wall in floor["walls"]:
        width_px = max(1, round(wall["thickness_mm"] / scale))
        draw.line([px(wall["p1"]), px(wall["p2"])], fill=WALL_RGB, width=width_px)

    out = io.BytesIO()
    img.save(out, format="PNG", optimize=True)
    return out.getvalue()
