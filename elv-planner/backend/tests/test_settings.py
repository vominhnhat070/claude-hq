"""Cấu hình: SECRET_KEY bắt buộc (kể cả test), ENV=test an toàn, CORS, ngưỡng mới."""

from __future__ import annotations

import pytest

import app.settings as settings_module
from app.settings import ConfigError, Settings, load_settings

STRONG = "x" * 40


def test_thieu_secret_key_bao_loi_ro_rang():
    with pytest.raises(ConfigError) as info:
        load_settings(_env_file=None, env="production", secret_key="")

    assert "SECRET_KEY" in str(info.value)


def test_secret_key_qua_ngan_bi_tu_choi():
    with pytest.raises(ConfigError) as info:
        load_settings(_env_file=None, env="production", secret_key="ngan")

    assert "quá ngắn" in str(info.value)


def test_moi_truong_test_van_bat_buoc_secret_key():
    with pytest.raises(ConfigError) as info:
        load_settings(
            _env_file=None, env="test", secret_key="", cookie_secure=False, domain="localhost"
        )

    assert "SECRET_KEY" in str(info.value)


def test_moi_truong_test_van_kiem_tra_do_dai_secret_key():
    with pytest.raises(ConfigError) as info:
        load_settings(
            _env_file=None, env="test", secret_key="ngan", cookie_secure=False, domain="localhost"
        )

    assert "quá ngắn" in str(info.value)


def test_khong_con_khoa_co_dinh_trong_ma_nguon():
    assert not hasattr(settings_module, "TEST_SECRET_KEY")


def test_moi_truong_test_bi_tu_choi_khi_cookie_secure_bat():
    with pytest.raises(ConfigError) as info:
        load_settings(
            _env_file=None, env="test", secret_key=STRONG, cookie_secure=True, domain="localhost"
        )

    assert "COOKIE_SECURE" in str(info.value)


def test_moi_truong_test_bi_tu_choi_khi_domain_khong_phai_localhost():
    with pytest.raises(ConfigError) as info:
        load_settings(
            _env_file=None,
            env="test",
            secret_key=STRONG,
            cookie_secure=False,
            domain="planner.noi-bo.local",
        )

    assert "localhost" in str(info.value)


def test_moi_truong_test_chap_nhan_localhost_http():
    settings = load_settings(
        _env_file=None, env="test", secret_key=STRONG, cookie_secure=False, domain="localhost"
    )

    assert settings.env == "test"


def test_secret_key_du_dai_duoc_nhan():
    settings = load_settings(_env_file=None, env="production", secret_key=STRONG)

    assert settings.secret_key == STRONG


def test_mac_dinh_mo_hinh_va_nguong():
    settings = load_settings(_env_file=None, env="production", secret_key=STRONG)

    assert settings.claude_vision_model == "claude-opus-5-5"
    assert settings.upload_max_mb == 25
    assert settings.retention_days == 90
    # Giá trị mặc định khai báo trong mã (môi trường kiểm thử có thể ghi đè bằng biến môi trường).
    assert Settings.model_fields["cookie_secure"].default is True


def test_gioi_han_moi_co_gia_tri_mac_dinh():
    settings = load_settings(_env_file=None, env="production", secret_key=STRONG)

    assert settings.account_lock_max_failures == 20
    assert settings.account_lock_window_minutes == 60
    assert settings.api_json_max_kb == 2048
    assert settings.max_versions_per_project == 50


def test_database_mac_dinh_la_sqlite_trong_data_dir(tmp_path):
    settings = load_settings(
        _env_file=None,
        env="production",
        secret_key=STRONG,
        data_dir=str(tmp_path),
        database_url="",
    )

    assert settings.effective_database_url.startswith("sqlite:///")
    assert settings.effective_database_url.endswith("elv_planner.db")


def test_database_url_tuy_chinh_duoc_giu_nguyen():
    settings = load_settings(
        _env_file=None,
        env="production",
        secret_key=STRONG,
        database_url="postgresql+psycopg://elv:mat@db/elv",
    )

    assert settings.effective_database_url == "postgresql+psycopg://elv:mat@db/elv"


def test_origin_cho_phep_lay_tu_domain_va_cors_origins():
    settings = load_settings(
        _env_file=None,
        env="development",
        secret_key=STRONG,
        domain="planner.noi-bo.local",
        cookie_secure=True,
        cors_origins="http://localhost:5173/, https://kho.noi-bo.local",
    )

    assert settings.allowed_origins == {
        "https://planner.noi-bo.local",
        "http://localhost:5173",
        "https://kho.noi-bo.local",
    }


def test_cors_dau_sao_bi_tu_choi_vi_co_credentials():
    with pytest.raises(ConfigError) as info:
        load_settings(_env_file=None, env="production", secret_key=STRONG, cors_origins="*")

    assert "*" in str(info.value)


def test_cors_chua_dau_sao_trong_danh_sach_cung_bi_tu_choi():
    with pytest.raises(ConfigError):
        load_settings(
            _env_file=None,
            env="production",
            secret_key=STRONG,
            cors_origins="https://kho.noi-bo.local, *",
        )


def test_cors_http_bi_tu_choi_o_production():
    with pytest.raises(ConfigError) as info:
        load_settings(
            _env_file=None,
            env="production",
            secret_key=STRONG,
            cors_origins="http://kho.noi-bo.local",
        )

    assert "https" in str(info.value)


def test_cors_http_localhost_duoc_nhan_khi_development():
    settings = load_settings(
        _env_file=None,
        env="development",
        secret_key=STRONG,
        cors_origins="http://localhost:5173",
    )

    assert "http://localhost:5173" in settings.allowed_origins


def test_cors_http_localhost_bi_tu_choi_o_production():
    with pytest.raises(ConfigError):
        load_settings(
            _env_file=None,
            env="production",
            secret_key=STRONG,
            cors_origins="http://localhost:5173",
        )


def test_cors_sai_giao_thuc_bi_tu_choi():
    with pytest.raises(ConfigError):
        load_settings(
            _env_file=None,
            env="development",
            secret_key=STRONG,
            cors_origins="ftp://kho.noi-bo.local",
        )


def test_cors_https_duoc_nhan_o_production():
    settings = load_settings(
        _env_file=None,
        env="production",
        secret_key=STRONG,
        cors_origins="https://kho.noi-bo.local",
    )

    assert "https://kho.noi-bo.local" in settings.allowed_origins


def test_settings_la_kieu_dung():
    settings = load_settings(
        _env_file=None, env="test", secret_key=STRONG, cookie_secure=False, domain="localhost"
    )

    assert isinstance(settings, Settings)


def test_cors_http_127_0_0_1_duoc_nhan_khi_development():
    settings = load_settings(
        _env_file=None,
        env="development",
        secret_key=STRONG,
        cors_origins="http://127.0.0.1:5173",
    )

    assert "http://127.0.0.1:5173" in settings.allowed_origins


def test_cors_http_127_0_0_1_duoc_nhan_khi_test():
    settings = load_settings(
        _env_file=None,
        env="test",
        secret_key=STRONG,
        cookie_secure=False,
        domain="localhost",
        cors_origins="http://127.0.0.1:8000",
    )

    assert "http://127.0.0.1:8000" in settings.allowed_origins


def test_cors_http_127_0_0_1_bi_tu_choi_o_production():
    with pytest.raises(ConfigError):
        load_settings(
            _env_file=None,
            env="production",
            secret_key=STRONG,
            cors_origins="http://127.0.0.1:5173",
        )
