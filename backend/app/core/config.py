from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Vidyapeethh API"
    app_env: str = "development"
    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/vidyapeethh"
    storage_dir: str = "./uploads"
    max_pdf_upload_bytes: int = 20 * 1024 * 1024  # 20 MB

    jwt_secret_key: str = "dev-only-insecure-secret-change-in-env"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 480
    admin_cookie_name: str = "vidyapeethh_admin_token"

    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    # Configurable AI provider settings (Gemini free-tier default, local Ollama option)
    ai_provider: str = "gemini"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2:3b"
    ai_timeout_seconds: float = 45.0
    ai_prompt_version: str = "v1"
    ai_rate_limit_per_minute: int = 10

    # Hybrid document extraction setting ('auto' enables Gemini Vision when GEMINI_API_KEY is set, else Tesseract fallback)
    vision_ai_provider: str = "auto"
    gemini_vision_model: str = "gemini-3.5-flash-lite"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def storage_path(self) -> Path:
        return Path(self.storage_dir).resolve()


@lru_cache
def get_settings() -> Settings:
    return Settings()
