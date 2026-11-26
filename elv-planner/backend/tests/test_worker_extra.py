"""Worker: scale xem trước PDF theo kích thước trang, tác vụ image-tiles (giải mã ảnh trong tiến trình con)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from PIL import Image

from app.analysis import worker

OUT = Path(__file__).resolve().parent / ".tmp_worker"


@pytest.fixture(autouse=True)
def _out_dir():
    OUT.mkdir(exist_ok=True)


def _run_main(capsys, argv):
    code = worker.main(argv)
    return code, json.loads(capsys.readouterr().out.strip())


class _FakeBitmap:
    def __init__(self, scale: float, w: float, h: float):
        self._size = (max(1, int(w * scale)), max(1, int(h * scale)))

    def to_pil(self):
        return Image.new("RGB", self._size, (255, 255, 255))


class _FakePage:
    def __init__(self, w: float, h: float):
        self.w, self.h = w, h
        self.scales: list[float] = []

    def get_size(self):
        return self.w, self.h

    def render(self, scale: float):
        self.scales.append(scale)
        return _FakeBitmap(scale, self.w, self.h)


class _FakePdf:
    def __init__(self, page: _FakePage):
        self.page = page

    def __len__(self) -> int:
        return 1

    def __getitem__(self, index: int) -> _FakePage:
        return self.page


@pytest.mark.parametrize(("w", "h", "expected"), [
    (3000.0, 2000.0, 1600 / 3000),  # trang rất lớn: không phóng to vượt PREVIEW_PX
    (595.0, 842.0, 1.5),            # A4: giữ tỉ lệ 1.5 như trước
])
def test_pdf_xem_truoc_scale_theo_kich_thuoc_trang(capsys, monkeypatch, w, h, expected):
    page = _FakePage(w, h)
    monkeypatch.setattr(worker, "_open_pdf", lambda path: _FakePdf(page))
    code, body = _run_main(capsys, ["pdf-prepare", str(OUT / "x.pdf"), str(OUT / "pp.png"), "5"])
    assert code == 0 and body["pages"] == 1
    assert page.scales == [pytest.approx(expected)]


def test_image_tiles_anh_nho_mot_o(capsys):
    src = OUT / "tiles-nho.png"
    Image.new("RGB", (800, 600), (255, 255, 255)).save(src)
    tiles_dir = OUT / "tiles-nho"
    tiles_dir.mkdir(exist_ok=True)
    code, body = _run_main(capsys, ["image-tiles", str(src), str(tiles_dir), "40000000", "2576", "12"])
    assert code == 0 and body["ok"] is True
    assert (body["width"], body["height"]) == (800, 600)
    assert len(body["tiles"]) == 1 and body["tiles"][0]["overview"] is False
    assert (tiles_dir / body["tiles"][0]["file"]).is_file()


def test_image_tiles_anh_lon_co_tong_quan_va_o_cat(capsys):
    src = OUT / "tiles-lon.png"
    Image.new("RGB", (4000, 2000), (255, 255, 255)).save(src)
    tiles_dir = OUT / "tiles-lon"
    tiles_dir.mkdir(exist_ok=True)
    code, body = _run_main(capsys, ["image-tiles", str(src), str(tiles_dir), "40000000", "2576", "12"])
    assert code == 0
    tiles = body["tiles"]
    assert tiles[0]["overview"] is True
    assert tiles[0]["scale"] == pytest.approx(4000 / 2576, rel=0.01)
    assert all((tiles_dir / t["file"]).is_file() for t in tiles)
    assert all(t["file"].startswith("tile-") and t["file"].endswith(".png") for t in tiles)


def test_image_tiles_qua_so_diem_anh(capsys):
    src = OUT / "tiles-qua.png"
    Image.new("RGB", (300, 200), (255, 255, 255)).save(src)
    tiles_dir = OUT / "tiles-qua"
    tiles_dir.mkdir(exist_ok=True)
    code, body = _run_main(capsys, ["image-tiles", str(src), str(tiles_dir), "1000", "2576", "12"])
    assert code == 1 and "điểm ảnh" in body["error"]


def test_image_tiles_khong_gioi_han_so_o_vuot_qua_max_calls(capsys):
    src = OUT / "tiles-many.png"
    Image.new("RGB", (5000, 5000), (255, 255, 255)).save(src)
    tiles_dir = OUT / "tiles-many"
    tiles_dir.mkdir(exist_ok=True)
    code, body = _run_main(capsys, ["image-tiles", str(src), str(tiles_dir), "100000000", "2576", "4"])
    assert code == 0
    assert len(body["tiles"]) <= 4
