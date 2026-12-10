"""Application configuration loaded and validated from environment variables."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Centralized, typed configuration for Reclaim AI."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_env: Literal["development", "test", "production"] = "development"
    port: int = Field(default=8080, ge=1, le=65535)
    log_level: str = "INFO"

    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    gemini_embedding_model: str = "gemini-embedding-001"

    session_secret: str = "dev-insecure-session-secret-change-in-production-min-32-chars"  # noqa: S105
    session_ttl_hours: int = Field(default=72, ge=1, le=720)
    cookie_secure: bool | None = None

    google_cloud_project: str = ""
    firestore_database: str = "(default)"
    database_url: str = ""
    db_pool_size: int = Field(default=5, ge=1, le=50)
    db_max_overflow: int = Field(default=5, ge=0, le=50)
    db_pool_recycle: int = Field(default=1800, ge=60, le=86400)
    db_echo: bool = False
    storage_backend: Literal["memory", "firestore", "postgres"] = "memory"

    max_upload_mb: int = Field(default=5, ge=1, le=20)
    max_images_per_report: int = Field(default=3, ge=1, le=5)
    max_image_pixels: int = Field(default=25_000_000, ge=100_000)
    max_json_body_bytes: int = Field(default=1_048_576, ge=65_536)
    ai_timeout_seconds: int = Field(default=30, ge=3, le=120)
    ai_max_retries: int = Field(default=2, ge=0, le=5)

    cors_origins: str = "http://localhost:5173,http://localhost:8080"

    # Hybrid matching weights (must sum to 1.0)
    weight_semantic: float = Field(default=0.35, ge=0.0, le=1.0)
    weight_visual: float = Field(default=0.30, ge=0.0, le=1.0)
    weight_geographical: float = Field(default=0.15, ge=0.0, le=1.0)
    weight_temporal: float = Field(default=0.10, ge=0.0, le=1.0)
    weight_distinctive: float = Field(default=0.10, ge=0.0, le=1.0)

    # Investigation bounds
    max_candidates_to_retrieve: int = Field(default=40, ge=5, le=200)
    min_match_score_threshold: float = Field(default=0.22, ge=0.0, le=1.0)

    # Verification & rate limiting
    max_verification_attempts_per_claim: int = Field(default=3, ge=1, le=10)
    max_verification_failures_window: int = Field(default=5, ge=1, le=20)
    verification_lockout_seconds: int = Field(default=900, ge=60, le=86400)

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def effective_cookie_secure(self) -> bool:
        if self.cookie_secure is not None:
            return self.cookie_secure
        return self.app_env == "production"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_gemini_configured(self) -> bool:
        return bool(self.gemini_api_key.strip())

    @model_validator(mode="after")
    def validate_security_and_weights(self) -> "Settings":
        total_weight = (
            self.weight_semantic
            + self.weight_visual
            + self.weight_geographical
            + self.weight_temporal
            + self.weight_distinctive
        )
        if abs(total_weight - 1.0) > 1e-6:
            raise ValueError(f"Matching weights must sum to 1.0, got {total_weight:.4f}")

        if self.app_env == "production":
            if self.storage_backend not in ("firestore", "postgres"):
                raise ValueError(
                    "Production requires STORAGE_BACKEND=postgres or STORAGE_BACKEND=firestore; "
                    "silent in-memory fallback is prohibited."
                )
            if self.storage_backend == "firestore" and not self.google_cloud_project.strip():
                raise ValueError("GOOGLE_CLOUD_PROJECT must be set in production when STORAGE_BACKEND=firestore.")
            if self.storage_backend == "postgres" and not self.database_url.strip():
                raise ValueError("DATABASE_URL must be set in production when STORAGE_BACKEND=postgres.")
            if (
                not self.session_secret
                or self.session_secret.startswith("dev-insecure")
                or self.session_secret.startswith("change-me")
                or len(self.session_secret) < 32
            ):
                raise ValueError("SESSION_SECRET must be a strong random secret (>=32 chars) in production.")
            if "*" in self.cors_origin_list:
                raise ValueError("Wildcard CORS origins are prohibited in production.")
            if self.cookie_secure is False:
                raise ValueError("COOKIE_SECURE cannot be disabled in production.")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
