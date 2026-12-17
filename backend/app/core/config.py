from functools import lru_cache
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_DEV_DATABASE_URL = "postgresql+psycopg://postgres:postgres@localhost:5432/vidyapeethh"
DEFAULT_DEV_JWT_SECRET = "dev-only-insecure-secret-change-in-env"
INSECURE_JWT_SECRETS = frozenset({
    DEFAULT_DEV_JWT_SECRET,
    "change-me-to-a-long-random-secret-string",
    "changeme",
    "secret",
    "jwt-secret",
})
PRODUCTION_ENV_NAMES = frozenset({"production", "prod"})
ALLOWED_PROD_SSL_MODES = frozenset({"require", "verify-ca", "verify-full"})
LOCAL_HOSTNAMES = frozenset({"localhost", "127.0.0.1", "::1", "0.0.0.0"})
MIN_PROD_JWT_SECRET_LENGTH = 32
MIN_PROD_JWT_UNIQUE_CHARS = 8


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    app_name: str = "Vidyapeethh API"
    app_env: str = "development"
    database_url: str = Field(default=DEFAULT_DEV_DATABASE_URL, repr=False)
    storage_dir: str = "./uploads"
    storage_backend: str = "local"
    supabase_url: str = ""
    supabase_service_role_key: str = Field(default="", repr=False)
    supabase_papers_bucket: str = "pyq-papers"
    supabase_syllabi_bucket: str = "syllabi"
    supabase_signed_url_expires_seconds: int = 60
    max_pdf_upload_bytes: int = 20 * 1024 * 1024  # 20 MB
    max_pyq_pdf_pages: int = 30
    max_syllabus_pdf_pages: int = 100

    jwt_secret_key: str = Field(default=DEFAULT_DEV_JWT_SECRET, repr=False)
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 480
    admin_cookie_name: str = "vidyapeethh_admin_token"

    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    allowed_hosts: str = ""

    # Configurable AI provider settings (Gemini free-tier default, local Ollama option)
    ai_provider: str = "gemini"
    gemini_api_key: str = Field(default="", repr=False)
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_fallback_models: str = "gemini-flash-lite-latest,gemini-3.1-flash-lite"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2:3b"
    ai_timeout_seconds: float = 45.0
    ai_prompt_version: str = "v1"
    ai_rate_limit_per_minute: int = 10

    # Rate-limiting & trusted reverse-proxy settings (Render edge / LB handling)
    login_rate_limit_attempts: int = 5
    login_rate_limit_window_seconds: int = 900
    analytics_rate_limit_per_minute: int = 60
    rate_limiter_max_keys: int = 10000
    trust_proxy_headers: bool | None = None
    trusted_proxy_cidrs: str = (
        "127.0.0.1/32,::1/128,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16,100.64.0.0/10"
    )
    trusted_outer_proxy_hops: int = 0

    # Hybrid document extraction setting ('auto' enables Gemini Vision when GEMINI_API_KEY is set, else Tesseract fallback)
    vision_ai_provider: str = "auto"
    gemini_vision_model: str = "gemini-3.5-flash-lite"
    ocr_enabled: bool = False

    @field_validator("app_env", mode="before")
    @classmethod
    def _normalize_app_env(cls, value: object) -> str:
        normalized = str(value or "development").strip().lower()
        if normalized in PRODUCTION_ENV_NAMES:
            return "production"
        return normalized or "development"

    @field_validator("storage_backend", mode="before")
    @classmethod
    def _normalize_storage_backend(cls, value: object) -> str:
        normalized = str(value or "local").strip().lower()
        if normalized not in {"local", "supabase"}:
            raise ValueError("STORAGE_BACKEND must be either 'local' or 'supabase'.")
        return normalized

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def effective_trust_proxy_headers(self) -> bool:
        if self.trust_proxy_headers is not None:
            return self.trust_proxy_headers
        return self.is_production

    @property
    def trusted_proxy_cidr_list(self) -> list[str]:
        return [c.strip() for c in self.trusted_proxy_cidrs.split(",") if c.strip()]

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.cors_origins.split(",") if o.strip()]

    @property
    def allowed_host_list(self) -> list[str]:
        return [h.strip() for h in self.allowed_hosts.split(",") if h.strip()]

    @property
    def storage_path(self) -> Path:
        return Path(self.storage_dir).resolve()

    def validate_storage_configuration(self) -> None:
        """Validate external storage configuration when Supabase Storage is selected."""
        if self.storage_backend != "supabase":
            return
        url = (self.supabase_url or "").strip().rstrip("/")
        if not url.startswith("https://") or len(url) <= len("https://"):
            raise ValueError(
                "SUPABASE_URL must be a valid https:// URL when STORAGE_BACKEND=supabase."
            )
        if not (self.supabase_service_role_key or "").strip():
            raise ValueError(
                "SUPABASE_SERVICE_ROLE_KEY must be configured when STORAGE_BACKEND=supabase."
            )
        if not (self.supabase_papers_bucket or "").strip() or not (self.supabase_syllabi_bucket or "").strip():
            raise ValueError(
                "SUPABASE_PAPERS_BUCKET and SUPABASE_SYLLABI_BUCKET must be configured when STORAGE_BACKEND=supabase."
            )
        if self.supabase_signed_url_expires_seconds < 10 or self.supabase_signed_url_expires_seconds > 3600:
            raise ValueError(
                "SUPABASE_SIGNED_URL_EXPIRES_SECONDS must be between 10 and 3600 seconds."
            )

    def validate_production_security(self) -> None:
        """Fail closed when running in production with insecure or local-only settings."""
        self.validate_storage_configuration()
        if not self.is_production:
            return

        self._validate_production_jwt_secret()
        self._validate_production_database_url()
        self._validate_production_cors_origins()

    def _validate_production_jwt_secret(self) -> None:
        secret = (self.jwt_secret_key or "").strip()
        if not secret or secret.lower() in INSECURE_JWT_SECRETS:
            raise ValueError(
                "Production JWT_SECRET_KEY must be set and must not use a default or placeholder value."
            )
        if len(secret) < MIN_PROD_JWT_SECRET_LENGTH:
            raise ValueError(
                f"Production JWT_SECRET_KEY must be at least {MIN_PROD_JWT_SECRET_LENGTH} characters long."
            )
        if len(set(secret)) < MIN_PROD_JWT_UNIQUE_CHARS:
            raise ValueError(
                "Production JWT_SECRET_KEY does not meet minimum character diversity requirements."
            )

    def _validate_production_database_url(self) -> None:
        raw_url = (self.database_url or "").strip()
        if not raw_url or raw_url == DEFAULT_DEV_DATABASE_URL:
            raise ValueError(
                "Production DATABASE_URL must be explicitly configured and must not use the local development default."
            )
        try:
            parsed = urlsplit(raw_url)
        except Exception as exc:
            raise ValueError("Production DATABASE_URL could not be parsed cleanly.") from exc

        scheme = parsed.scheme.lower()
        if scheme != "postgresql" and not scheme.startswith("postgresql+"):
            raise ValueError(
                "Production DATABASE_URL must use a PostgreSQL dialect scheme."
            )

        host = (parsed.hostname or "").strip().lower()
        if not host or host in LOCAL_HOSTNAMES:
            raise ValueError(
                "Production DATABASE_URL must target a non-local PostgreSQL host."
            )

        ssl_modes = [
            v.strip().lower()
            for v in parse_qs(parsed.query, keep_blank_values=True).get("sslmode", [])
            if v.strip()
        ]
        if not ssl_modes or any(mode not in ALLOWED_PROD_SSL_MODES for mode in ssl_modes):
            raise ValueError(
                "Production DATABASE_URL must require SSL (sslmode=require, verify-ca, or verify-full)."
            )

    def _validate_production_cors_origins(self) -> None:
        raw_origins = [o.strip() for o in self.cors_origins.split(",") if o.strip()]
        if not raw_origins:
            raise ValueError(
                "Production CORS_ORIGINS must specify at least one explicit trusted HTTPS origin."
            )
        for origin in raw_origins:
            if "*" in origin:
                raise ValueError(
                    "Production CORS_ORIGINS must not contain wildcard origins."
                )
            try:
                parsed = urlsplit(origin)
            except Exception as exc:
                raise ValueError("Production CORS_ORIGINS contains an invalid origin URL.") from exc

            if parsed.scheme.lower() != "https":
                raise ValueError(
                    "Production CORS_ORIGINS must only allow explicit https:// origins."
                )
            host = (parsed.hostname or "").strip().lower()
            if not parsed.netloc or not host:
                raise ValueError("Production CORS_ORIGINS contains a malformed origin URL.")
            if host in LOCAL_HOSTNAMES:
                raise ValueError(
                    "Production CORS_ORIGINS must not allow localhost or loopback origins."
                )
            if (
                (parsed.path and parsed.path != "/")
                or parsed.query
                or parsed.fragment
                or parsed.username
                or parsed.password
            ):
                raise ValueError(
                    "Production CORS_ORIGINS entries must be bare scheme://host[:port] origins."
                )

    @model_validator(mode="after")
    def _validate_security_post_init(self) -> "Settings":
        self.validate_production_security()
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
