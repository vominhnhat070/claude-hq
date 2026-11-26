"""Kiểm tra cấu hình triển khai bằng văn bản: docker-compose.yml, deploy/Caddyfile, .gitignore.

Không có Docker trên máy phát triển nên các test này kiểm tra cấu hình tĩnh. Kiểm chứng thật
ghi trong DEPLOY.md. Không dùng PyYAML (không có trong môi trường), chỉ đọc văn bản.
"""

from __future__ import annotations

import ipaddress
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # elv-planner/


def _compose() -> str:
    return (ROOT / "docker-compose.yml").read_text(encoding="utf-8")


def _block(text: str, service: str) -> str:
    match = re.search(rf"^  {service}:\n(.*?)(?=^  \w+:\n|^volumes:|\Z)", text, re.S | re.M)
    assert match, f"Không tìm thấy service {service}"
    return match.group(1)


def test_compose_khong_con_wildcard_forwarded_allow_ips():
    text = _compose()

    assert not re.search(r"FORWARDED_ALLOW_IPS:\s*['\"]?\*", text)


def test_forwarded_allow_ips_la_ip_co_dinh_cua_caddy():
    text = _compose()
    app = _block(text, "app")
    caddy = _block(text, "caddy")

    trusted = re.search(r"FORWARDED_ALLOW_IPS:\s*['\"]?([0-9.]+)['\"]?", app)
    caddy_ip = re.search(r"ipv4_address:\s*([0-9.]+)", caddy)
    assert trusted and caddy_ip
    assert trusted.group(1) == caddy_ip.group(1)


def test_mang_user_defined_co_subnet_co_dinh_chua_ca_hai_service():
    text = _compose()
    subnet = re.search(r"subnet:\s*([0-9./]+)", text)
    assert subnet, "Thiếu subnet cố định"
    network = ipaddress.ip_network(subnet.group(1))
    app_ip = ipaddress.ip_address(re.search(r"ipv4_address:\s*([0-9.]+)", _block(text, "app")).group(1))
    caddy_ip = ipaddress.ip_address(re.search(r"ipv4_address:\s*([0-9.]+)", _block(text, "caddy")).group(1))

    assert app_ip in network
    assert caddy_ip in network
    assert "elvnet" in text or "networks:" in text


def test_caddy_khong_dung_env_file_chi_co_bien_domain():
    caddy = _block(_compose(), "caddy")

    assert "env_file" not in caddy
    lines = caddy.split("environment:", 1)[1].splitlines()[1:]
    entries = []
    for line in lines:
        if not line.startswith("      "):  # hết mục environment khi gặp khóa cùng cấp (4 khoảng trắng)
            break
        entries.append(line.strip())
    assert entries == ["DOMAIN: ${DOMAIN:?Thiếu DOMAIN trong .env}"]


def test_caddy_va_app_gioi_han_quyen_chay():
    text = _compose()
    for service in ("app", "caddy"):
        block = _block(text, service)
        assert "cap_drop:" in block and "- ALL" in block, service
        assert "no-new-privileges:true" in block, service
        assert "pids_limit:" in block, service


def test_caddy_duoc_cap_bind_port_thap_sau_khi_bo_het_quyen():
    caddy = _block(_compose(), "caddy")

    assert "cap_add:" in caddy and "NET_BIND_SERVICE" in caddy


def test_app_chay_read_only_co_tmpfs():
    app = _block(_compose(), "app")

    assert "read_only: true" in app
    assert "tmpfs:" in app and "/tmp" in app


def test_caddy_co_healthcheck():
    caddy = _block(_compose(), "caddy")

    assert "healthcheck:" in caddy


def test_caddyfile_ghi_de_x_forwarded_for_bang_remote_host():
    caddyfile = (ROOT / "deploy" / "Caddyfile").read_text(encoding="utf-8")

    assert re.search(
        r"reverse_proxy app:8000 \{\s*header_up X-Forwarded-For \{remote_host\}\s*\}",
        caddyfile,
    )
    assert "{remote_addr}" not in caddyfile


def test_gitignore_chan_khoa_va_ban_sao_luu():
    gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()

    for pattern in ("*.pem", "*.key", "*.dump", "*.bak"):
        assert pattern in gitignore, pattern


def _dockerignore_lines() -> list[str]:
    text = (ROOT / ".dockerignore").read_text(encoding="utf-8")
    return [line.strip() for line in text.splitlines() if line.strip() and not line.strip().startswith("#")]


def test_dockerignore_loai_ca_thu_muc_samples_nhung_giu_plan_mau():
    lines = _dockerignore_lines()

    assert "samples/" not in lines  # thư mục samples/ không còn bị loại nguyên khối
    assert lines.index("samples/*") < lines.index("!samples/*.plan.json")


def test_dockerignore_khong_dua_dxf_mau_va_script_vao_image():
    lines = _dockerignore_lines()
    # Không có mục nào mở lại file DXF hoặc script sinh mẫu.
    assert not any(line.startswith("!") and ("dxf" in line or "make_samples" in line) for line in lines)
    assert "samples/*" in lines


def test_dockerfile_copy_thu_muc_samples_vao_image():
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")

    assert re.search(r"^COPY samples /app/samples\s*$", dockerfile, re.M)


def test_dockerfile_copy_schema_va_rules_cung_backend_app():
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")

    assert re.search(r"^COPY backend/app /app/backend/app\s*$", dockerfile, re.M)
    assert (ROOT / "backend" / "app" / "schemas" / "plan.schema.json").is_file()
    assert (ROOT / "backend" / "app" / "config" / "rules.json").is_file()
