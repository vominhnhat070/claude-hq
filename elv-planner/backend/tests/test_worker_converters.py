"""Kiểm thử tác vụ worker gọi trực tiếp trong tiến trình (để coverage đo được) và nhánh chuyển DWG."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from PIL import Image

from app.analysis import converters, worker
from app.analysis.sandbox import run_worker
from app.errors import AppError
from tests.helpers import ROOT

SAMPLE_DXF = ROOT / "samples" / "nha-o-1-tang.dxf"
OUT = Path(__file__).resolve().parent / ".tmp_worker"


@pytest.fixture(autouse=True)
def _out_dir():
    OUT.mkdir(exist_ok=True)
    return OUT


def _run_main(capsys, argv):
    code = worker.main(argv)
    out = capsys.readouterr().out.strip()
    return code, json.loads(out)


def _png(path: Path, size=(300, 200)) -> Path:
    Image.new("RGB", size, (255, 255, 255)).save(path, format="PNG")
    return path


def _pdf(path: Path, pages: int) -> Path:
    frames = [Image.new("RGB", (300, 200), (255, 255, 255)) for _ in range(pages)]
    frames[0].save(path, format="PDF", save_all=True, append_images=frames[1:])
    return path


def test_worker_khong_co_tac_vu(capsys):
    code, body = _run_main(capsys, [])
    assert code == 1 and body["ok"] is False


def test_worker_tac_vu_la(capsys):
    code, body = _run_main(capsys, ["khong-co", "a"])
    assert code == 1 and "không được hỗ trợ" in body["error"]


def test_dxf_prepare_tao_anh_xem_truoc(capsys):
    out = OUT / "p1.png"
    code, body = _run_main(capsys, ["dxf-prepare", str(SAMPLE_DXF), str(out), "200000"])
    assert code == 0 and body["ok"] and body["preview"] is True
    assert out.read_bytes().startswith(b"\x89PNG")


def test_dxf_prepare_qua_nhieu_thuc_the(capsys):
    code, body = _run_main(capsys, ["dxf-prepare", str(SAMPLE_DXF), str(OUT / "x.png"), "5"])
    assert code == 1 and "thực thể" in body["error"]


def test_dxf_prepare_file_hong(capsys):
    bad = OUT / "hong.dxf"
    bad.write_bytes(b"0\nSECTION\n2\nENTITIES\n0\nLINE\n10\nabc\n")
    code, body = _run_main(capsys, ["dxf-prepare", str(bad), str(OUT / "y.png"), "100"])
    assert code == 1 and "DXF" in body["error"]


def test_dxf_prepare_khong_co_net_khong_co_xem_truoc(capsys):
    empty = OUT / "rong.dxf"
    import ezdxf

    ezdxf.new("R2013").saveas(str(empty))
    code, body = _run_main(capsys, ["dxf-prepare", str(empty), str(OUT / "z.png"), "100"])
    assert code == 0 and body["preview"] is False


def test_dxf_plan_tra_ket_qua(capsys):
    code, body = _run_main(capsys, ["dxf-plan", str(SAMPLE_DXF), "200000"])
    assert code == 0
    assert body["result"]["plan"]["floors"][0]["rooms"]


def test_dxf_plan_loi_tra_thong_bao(capsys):
    code, body = _run_main(capsys, ["dxf-plan", str(SAMPLE_DXF), "3"])
    assert code == 1 and "thực thể" in body["error"]


def test_image_prepare_anh_hop_le(capsys):
    img = _png(OUT / "a.png")
    code, body = _run_main(capsys, ["image-prepare", str(img), str(OUT / "a-prev.png"), "1000000", "100"])
    assert code == 0 and body["width"] == 300 and body["height"] == 200


def test_image_prepare_qua_so_diem_anh(capsys):
    img = _png(OUT / "b.png")
    code, body = _run_main(capsys, ["image-prepare", str(img), str(OUT / "b-prev.png"), "1000", "100"])
    assert code == 1 and "điểm ảnh" in body["error"]


def test_image_prepare_file_hong(capsys):
    bad = OUT / "hong.png"
    bad.write_bytes(b"\x89PNG\r\n\x1a\n" + b"rac" * 20)
    code, body = _run_main(capsys, ["image-prepare", str(bad), str(OUT / "c.png"), "1000000", "100"])
    assert code == 1 and "Không đọc được ảnh" in body["error"]


def test_pdf_prepare_hop_le_va_qua_so_trang(capsys):
    pdf = _pdf(OUT / "ok.pdf", 2)
    code, body = _run_main(capsys, ["pdf-prepare", str(pdf), str(OUT / "p.png"), "5"])
    assert code == 0 and body["pages"] == 2
    code, body = _run_main(capsys, ["pdf-prepare", str(pdf), str(OUT / "p2.png"), "1"])
    assert code == 1 and "tối đa 1 trang" in body["error"]


def test_pdf_prepare_file_hong(capsys):
    bad = OUT / "hong.pdf"
    bad.write_bytes(b"%PDF-1.4 rac")
    code, body = _run_main(capsys, ["pdf-prepare", str(bad), str(OUT / "q.png"), "5"])
    assert code == 1 and "PDF" in body["error"]


def test_pdf_page_trang_hop_le_va_khong_hop_le(capsys):
    pdf = _pdf(OUT / "pg.pdf", 1)
    code, body = _run_main(capsys, ["pdf-page", str(pdf), "1", str(OUT / "pg.png"), "800"])
    assert code == 0 and body["width"] > 0
    code, body = _run_main(capsys, ["pdf-page", str(pdf), "9", str(OUT / "pg2.png"), "800"])
    assert code == 1 and "Số trang" in body["error"]


def test_run_worker_nem_loi_422_khi_qua_thoi_gian(monkeypatch):
    from app.analysis.procs import Outcome

    monkeypatch.setattr("app.analysis.sandbox.run_limited",
                        lambda *a, **k: Outcome(None, b"", b"", True))
    with pytest.raises(AppError) as info:
        run_worker("dxf-plan", ["x"], timeout=1)
    assert info.value.status_code == 422
    assert "quá lâu" in info.value.message


def test_run_worker_khong_khoi_dong_duoc(monkeypatch):
    def boom(*args, **kwargs):
        raise OSError("không chạy")

    monkeypatch.setattr("app.analysis.procs.subprocess.Popen", boom)
    with pytest.raises(AppError) as info:
        run_worker("dxf-plan", ["x"], timeout=5)
    assert info.value.status_code == 500


def test_run_worker_dau_ra_khong_phai_json(monkeypatch):
    from app.analysis.procs import Outcome

    monkeypatch.setattr("app.analysis.sandbox.run_limited",
                        lambda *a, **k: Outcome(0, b"rac khong phai json", b"", False))
    with pytest.raises(AppError) as info:
        run_worker("dxf-plan", ["x"], timeout=5)
    assert info.value.status_code == 422


def test_run_worker_gioi_han_va_moi_truong_toi_thieu(monkeypatch):
    """Worker chạy với môi trường tối thiểu, thư mục tạm, bộ nhớ theo cấu hình, không có khóa."""
    from app.analysis.procs import Outcome
    from app.settings import get_settings

    seen = {}

    def fake(cmd, **kwargs):
        seen.update(kwargs)
        return Outcome(0, b'{"ok": true}', b"", False)

    monkeypatch.setenv("SECRET_KEY", "khoa-bi-mat-thu-nghiem-khong-duoc-lo-ra-0123456789")
    monkeypatch.setenv("CLAUDE_API_KEY", "khoa-api-thu-nghiem")
    monkeypatch.setattr("app.analysis.sandbox.run_limited", fake)
    run_worker("dxf-plan", ["x"], timeout=5)
    assert "SECRET_KEY" not in seen["env"] and "CLAUDE_API_KEY" not in seen["env"]
    assert "DATABASE_URL" not in seen["env"]
    assert seen["memory_bytes"] == get_settings().worker_memory_mb * 1024 * 1024
    assert "elv-worker-" in seen["cwd"]
    assert seen["max_processes"] == 2


# ---------------------------------------------------------------- DWG
def test_chuyen_dwg_bang_dwg2dxf(monkeypatch):
    src = OUT / "ban.dwg"
    src.write_bytes(b"AC1027" + bytes(10))
    dst = OUT / "ban.converted.dxf"
    monkeypatch.setattr(converters, "find_converter", lambda: ("dwg2dxf", "dwg2dxf"))

    def fake_run(cmd, timeout, cwd):
        assert cmd[0] == "dwg2dxf" and "-o" in cmd
        Path(cmd[cmd.index("-o") + 1]).write_bytes(b"0\nSECTION\n")

    monkeypatch.setattr(converters, "_run", fake_run)
    converters.convert_dwg_to_dxf(src, dst)
    assert dst.is_file()


def test_dwg2dxf_khong_tao_file_bao_loi(monkeypatch):
    src = OUT / "rong.dwg"
    src.write_bytes(b"AC1027")
    monkeypatch.setattr(converters, "find_converter", lambda: ("dwg2dxf", "dwg2dxf"))
    monkeypatch.setattr(converters, "_run", lambda cmd, timeout, cwd: None)
    with pytest.raises(AppError) as info:
        converters.convert_dwg_to_dxf(src, OUT / "khong.dxf")
    assert info.value.status_code == 422


def test_chuyen_dwg_bang_oda(monkeypatch):
    src = OUT / "oda.dwg"
    src.write_bytes(b"AC1027")
    dst = OUT / "oda.converted.dxf"
    monkeypatch.setattr(converters, "find_converter", lambda: ("oda", "ODAFileConverter"))

    def fake_run(cmd, timeout, cwd):
        assert cmd[0] == "ODAFileConverter" and cmd[-3:] == ["DXF", "0", "1"]
        out_dir = Path(cmd[2])
        (out_dir / "entree.dxf").write_bytes(b"0\nSECTION\n")

    monkeypatch.setattr(converters, "_run", fake_run)
    converters.convert_dwg_to_dxf(src, dst)
    assert dst.read_bytes().startswith(b"0\nSECTION")


def test_oda_khong_ra_file_bao_loi(monkeypatch):
    src = OUT / "oda2.dwg"
    src.write_bytes(b"AC1027")
    monkeypatch.setattr(converters, "find_converter", lambda: ("oda", "ODAFileConverter"))
    monkeypatch.setattr(converters, "_run", lambda cmd, timeout, cwd: None)
    with pytest.raises(AppError):
        converters.convert_dwg_to_dxf(src, OUT / "x2.dxf")


def test_chay_cong_cu_loi_va_timeout(monkeypatch, tmp_path):
    from app.analysis.procs import Outcome

    monkeypatch.setattr(converters, "run_limited", lambda *a, **k: Outcome(3, b"", b"", False))
    with pytest.raises(AppError):
        converters._run(["x"], 5, tmp_path)

    monkeypatch.setattr(converters, "run_limited", lambda *a, **k: Outcome(None, b"", b"", True))
    with pytest.raises(AppError) as info:
        converters._run(["x"], 5, tmp_path)
    assert "quá lâu" in info.value.message


def test_chuyen_dwg_chay_voi_moi_truong_toi_thieu_va_thu_muc_tam(monkeypatch, tmp_path):
    from app.analysis.procs import Outcome

    src = tmp_path / "ban.dwg"
    src.write_bytes(b"AC1027" + bytes(10))
    monkeypatch.setenv("SECRET_KEY", "khoa-bi-mat-thu-nghiem-khong-duoc-lo-ra-0123456789")
    monkeypatch.setenv("DATABASE_URL", "sqlite:///khong-duoc-dung.db")
    monkeypatch.setattr(converters, "find_converter", lambda: ("dwg2dxf", "dwg2dxf"))
    seen = {}

    def fake(cmd, **kwargs):
        seen.update(kwargs)
        Path(cmd[cmd.index("-o") + 1]).write_bytes(b"0\nSECTION\n")
        return Outcome(0, b"", b"", False)

    monkeypatch.setattr(converters, "run_limited", fake)
    converters.convert_dwg_to_dxf(src, tmp_path / "ra.dxf")
    assert "SECRET_KEY" not in seen["env"] and "DATABASE_URL" not in seen["env"]
    assert "elv-dwg-" in seen["cwd"] and "elv-planner" not in seen["cwd"]
    assert seen["max_processes"] == converters.MAX_CONVERTER_PROCESSES
    assert (tmp_path / "ra.dxf").read_bytes().startswith(b"0\nSECTION")
    assert not (tmp_path / "ra.dxf.part").exists()


def test_tim_cong_cu_uu_tien_oda_cau_hinh(monkeypatch, tmp_path):
    from app.settings import get_settings

    fake = tmp_path / "ODAFileConverter.exe"
    fake.write_bytes(b"MZ")
    monkeypatch.setattr(get_settings(), "oda_converter_path", str(fake))
    assert converters.find_converter() == ("oda", str(fake))
    monkeypatch.setattr(get_settings(), "oda_converter_path", "")
    monkeypatch.setattr(converters.shutil, "which", lambda name: None)
    assert converters.find_converter() is None
    with pytest.raises(AppError) as info:
        converters.convert_dwg_to_dxf(fake, OUT / "nope.dxf")
    assert "ODA_CONVERTER_PATH" in info.value.message and "dwg2dxf" in info.value.message
