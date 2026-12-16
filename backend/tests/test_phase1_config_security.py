from pydantic import ValidationError
import pytest

from app.core.config import (
    DEFAULT_DEV_DATABASE_URL,
    DEFAULT_DEV_JWT_SECRET,
    Settings,
)
from app.core.database import build_database_connect_args
from app.main import create_app

VALID_PROD_JWT = "xK9#vP2!mN7$qR4@wT8&zB5*cL3^jF6_yH1+dG0="
VALID_PROD_DB = "postgresql+psycopg://appuser:Sup3rStr0ngDbPw!@db.supabase.co:6543/postgres?sslmode=require"
VALID_PROD_CORS = "https://vidyapeethh.vercel.app"


def _make_prod_settings(**overrides) -> Settings:
    params = {
        "_env_file": None,
        "app_env": "production",
        "jwt_secret_key": VALID_PROD_JWT,
        "database_url": VALID_PROD_DB,
        "cors_origins": VALID_PROD_CORS,
    }
    params.update(overrides)
    return Settings(**params)


def test_development_defaults_remain_compatible(monkeypatch) -> None:
    monkeypatch.delenv("OCR_ENABLED", raising=False)
    cfg = Settings(_env_file=None)
    assert cfg.app_env == "development"
    assert cfg.is_production is False
    assert cfg.ocr_enabled is False
    assert cfg.database_url == DEFAULT_DEV_DATABASE_URL
    assert cfg.jwt_secret_key == DEFAULT_DEV_JWT_SECRET
    assert cfg.cors_origin_list == ["http://localhost:3000", "http://127.0.0.1:3000"]
    assert build_database_connect_args(cfg) == {}


def test_valid_production_settings_and_env_normalization() -> None:
    cfg = _make_prod_settings(
        app_env="  PROD  ",
        cors_origins="https://vidyapeethh.vercel.app/, https://www.vidyapeethh.in",
    )
    assert cfg.app_env == "production"
    assert cfg.is_production is True
    assert cfg.cors_origin_list == [
        "https://vidyapeethh.vercel.app",
        "https://www.vidyapeethh.in",
    ]
    assert build_database_connect_args(cfg) == {"sslmode": "require"}


@pytest.mark.parametrize(
    "bad_secret",
    [
        "",
        "   ",
        DEFAULT_DEV_JWT_SECRET,
        "change-me-to-a-long-random-secret-string",
        "too-short-secret-value-1234567",
        "a" * 48,
        "abc123" * 8,
    ],
)
def test_production_rejects_missing_default_weak_jwt_secret_without_leaking_value(
    bad_secret: str,
) -> None:
    sentinel = "SecretValueSentinel999!"
    test_secret = bad_secret if bad_secret.strip() else bad_secret
    with pytest.raises(ValidationError) as exc_info:
        _make_prod_settings(jwt_secret_key=test_secret)
    err_str = str(exc_info.value)
    assert "JWT_SECRET_KEY" in err_str
    if len(test_secret.strip()) >= 8:
        assert test_secret not in err_str

    with pytest.raises(ValidationError) as exc_short:
        _make_prod_settings(jwt_secret_key=sentinel)
    assert sentinel not in str(exc_short.value)


@pytest.mark.parametrize(
    "bad_db_url",
    [
        "",
        DEFAULT_DEV_DATABASE_URL,
        "postgresql+psycopg://user:SecretDbPass123!@localhost:5432/vidyapeethh?sslmode=require",
        "postgresql+psycopg://user:SecretDbPass123!@127.0.0.1:5432/vidyapeethh?sslmode=require",
        "postgresql+psycopg://user:SecretDbPass123!@[::1]:5432/vidyapeethh?sslmode=require",
        "postgresql+psycopg://user:SecretDbPass123!@db.supabase.co:5432/postgres",
        "postgresql+psycopg://user:SecretDbPass123!@db.supabase.co:5432/postgres?sslmode=disable",
        "postgresql+psycopg://user:SecretDbPass123!@db.supabase.co:5432/postgres?sslmode=allow",
        "postgresql+psycopg://user:SecretDbPass123!@db.supabase.co:5432/postgres?sslmode=prefer",
        "sqlite:///./prod.db?sslmode=require",
    ],
)
def test_production_rejects_insecure_or_local_database_url_without_leaking_url(
    bad_db_url: str,
) -> None:
    with pytest.raises(ValidationError) as exc_info:
        _make_prod_settings(database_url=bad_db_url)
    err_str = str(exc_info.value)
    assert "DATABASE_URL" in err_str
    assert "SecretDbPass123!" not in err_str
    assert "db.supabase.co" not in err_str


@pytest.mark.parametrize("ssl_mode", ["require", "verify-ca", "verify-full"])
def test_production_accepts_strong_ssl_modes_and_enforces_connect_args(ssl_mode: str) -> None:
    cfg = _make_prod_settings(
        database_url=f"postgresql+psycopg://app:StrongPass!@db.supabase.co:6543/postgres?sslmode={ssl_mode}"
    )
    assert build_database_connect_args(cfg) == {"sslmode": ssl_mode}


@pytest.mark.parametrize(
    "bad_cors",
    [
        "",
        "*",
        "https://vidyapeethh.vercel.app,*",
        "https://*.vercel.app",
        "http://vidyapeethh.vercel.app",
        "https://localhost:3000",
        "https://127.0.0.1:3000",
        "https://[::1]:3000",
        "https://vidyapeethh.vercel.app/admin",
        "https://vidyapeethh.vercel.app?foo=bar",
    ],
)
def test_production_rejects_wildcard_http_or_local_cors_origins(bad_cors: str) -> None:
    with pytest.raises(ValidationError) as exc_info:
        _make_prod_settings(cors_origins=bad_cors)
    assert "CORS_ORIGINS" in str(exc_info.value)


def test_settings_repr_redacts_sensitive_fields() -> None:
    cfg = _make_prod_settings(gemini_api_key="AIzaSyFakeSecretDoNotPrint12345")
    text = repr(cfg)
    assert VALID_PROD_JWT not in text
    assert "Sup3rStr0ngDbPw!" not in text
    assert "AIzaSyFakeSecretDoNotPrint12345" not in text


def test_create_app_fails_closed_even_with_tampered_production_settings() -> None:
    tampered = Settings.model_construct(
        app_name="Vidyapeethh API",
        app_env="production",
        database_url=DEFAULT_DEV_DATABASE_URL,
        jwt_secret_key=DEFAULT_DEV_JWT_SECRET,
        cors_origins="*",
    )
    with pytest.raises(ValueError):
        create_app(settings_override=tampered)

    valid_prod = _make_prod_settings()
    prod_app = create_app(settings_override=valid_prod)
    assert prod_app.title == "Vidyapeethh API"
