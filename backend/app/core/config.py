from functools import lru_cache
import os
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


DEFAULT_DEV_SECRET = "change-me-in-production-use-at-least-32-random-bytes"


class Settings(BaseSettings):
    """Backend-only configuration loaded from environment variables or .env.

    Never expose these settings to the frontend bundle.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = "ScanExp API"
    app_env: Literal["development", "staging", "production", "test"] = "development"
    app_debug: bool = False
    api_v1_prefix: str = "/v1"
    log_level: str = "INFO"
    log_json: bool = False

    # Server
    host: str = "127.0.0.1"
    port: int = 8000

    # CORS — comma-separated list of allowed origins
    cors_allowed_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    # Database (PostgreSQL via asyncpg; sqlite+aiosqlite allowed for automated tests)
    database_url: str = "postgresql+asyncpg://scanexp:scanexp_dev_password@localhost:5432/scanexp"
    database_echo: bool = False
    database_pool_size: int = 10
    database_max_overflow: int = 20

    # Security & session cookies
    secret_key: str = Field(default=DEFAULT_DEV_SECRET, repr=False)
    session_cookie_name: str = "scanexp_session"
    session_cookie_secure: bool = False
    session_cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    session_cookie_domain: str | None = None
    session_ttl_hours: int = Field(default=720, ge=1, le=8760)

    # Upload validation & object storage
    max_upload_images_per_scan: int = Field(default=6, ge=1, le=20)
    max_upload_bytes: int = Field(default=10 * 1024 * 1024, ge=1024)
    upload_url_expiry_seconds: int = Field(default=600, ge=60, le=3600)
    storage_backend: Literal["local", "s3"] = "local"
    local_storage_dir: str = "./var/uploads"

    # Optional S3-compatible object storage secrets (never logged or returned)
    s3_bucket: str | None = None
    s3_region: str | None = None
    s3_endpoint_url: str | None = None
    s3_access_key_id: str | None = Field(default=None, repr=False)
    s3_secret_access_key: str | None = Field(default=None, repr=False)

    # Pipeline providers (OCR & modular LLM integration)
    redis_url: str | None = None
    ocr_provider: str = "auto"
    llm_provider: str = "groq"
    llm_model: str = ""
    llm_vision_model: str = "qwen/qwen3.8-27b"
    llm_base_url: str | None = None
    llm_timeout_seconds: float = Field(default=30.0, ge=2.0, le=120.0)
    llm_api_key: str | None = Field(default=None, repr=False)
    embedding_api_key: str | None = Field(default=None, repr=False)
    analysis_prompt_version: str = "v1.0.0"

    # Scientific evidence retrieval & RAG
    retrieval_enabled_live: bool = True
    retrieval_timeout_seconds: float = Field(default=8.0, ge=1.0, le=60.0)
    retrieval_cache_ttl_hours: int = Field(default=168, ge=1, le=8760)
    retrieval_max_passages_per_source: int = Field(default=3, ge=1, le=10)
    ncbi_api_key: str | None = Field(default=None, repr=False)
    openfda_api_key: str | None = Field(default=None, repr=False)

    # Abuse protection. Raise these if real users share addresses (mobile carrier NAT).
    rate_limit_enabled: bool = True
    # Header the trusted edge proxy sets to the real client IP. Render serves through
    # Cloudflare, which overwrites CF-Connecting-IP. Leave empty if there is no proxy.
    client_ip_header: str = Field(
        default_factory=lambda: "cf-connecting-ip" if os.getenv("RENDER") else ""
    )
    rate_limit_sessions_per_ip_hour: int = Field(default=60, ge=1)
    rate_limit_register_per_ip_hour: int = Field(default=10, ge=1)
    rate_limit_login_per_ip_15m: int = Field(default=50, ge=1)
    rate_limit_login_per_ip_email_15m: int = Field(default=10, ge=1)
    rate_limit_login_per_email_hour: int = Field(default=50, ge=1)
    rate_limit_guest_scans_per_ip_day: int = Field(default=30, ge=1)
    rate_limit_ai_per_user_hour: int = Field(default=40, ge=1)
    rate_limit_ai_per_ip_hour: int = Field(default=150, ge=1)
    rate_limit_retrieval_per_ip_hour: int = Field(default=60, ge=1)

    # Expired photo and old rate-limit row cleanup
    maintenance_interval_seconds: int = Field(default=3600, ge=60)

    # Domain defaults & versioning
    default_retention_days: int = Field(default=30, ge=1, le=365)
    disclaimer_version: str = "v1.0.0"
    corpus_snapshot_id: str = "uninitialized"

    @field_validator("log_level")
    @classmethod
    def normalize_log_level(cls, value: str) -> str:
        return value.upper()

    @field_validator("api_v1_prefix")
    @classmethod
    def normalize_prefix(cls, value: str) -> str:
        cleaned = value.strip().rstrip("/")
        if not cleaned.startswith("/"):
            cleaned = f"/{cleaned}"
        return cleaned

    @property
    def cors_origins(self) -> list[str]:
        origins = [item.strip().rstrip("/") for item in self.cors_allowed_origins.split(",")]
        return [origin for origin in origins if origin]

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @model_validator(mode="after")
    def validate_production_security(self) -> "Settings":
        if self.app_env == "production":
            if self.secret_key == DEFAULT_DEV_SECRET or len(self.secret_key) < 32:
                raise ValueError(
                    "SECRET_KEY must be set to a strong random value (32+ chars) in production."
                )
            if not self.session_cookie_secure:
                raise ValueError("SESSION_COOKIE_SECURE must be True in production.")
            if "*" in self.cors_origins:
                raise ValueError("CORS_ALLOWED_ORIGINS cannot contain '*' when credentials are used.")
        if self.storage_backend == "s3" and not self.s3_bucket:
            raise ValueError("S3_BUCKET must be configured when STORAGE_BACKEND=s3.")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
