"""Unit tests for PostgreSQL URL normalization, production config guards, logging redaction, and HTTP headers."""

import pytest
from app.core.config import Settings
from app.core.logging import redact_value
from app.db.session import normalize_database_url
from pydantic import ValidationError
from tests.conftest import build_test_app, open_authed_client


def test_normalize_database_url_variants():
    assert (
        normalize_database_url("postgres://user:pass@dpg-host:5432/reclaim_ai")
        == "postgresql+psycopg://user:pass@dpg-host:5432/reclaim_ai"
    )
    assert (
        normalize_database_url("postgresql://user:pass@host:5432/reclaim_ai?sslmode=require")
        == "postgresql+psycopg://user:pass@host:5432/reclaim_ai?sslmode=require"
    )
    assert (
        normalize_database_url("postgresql+psycopg2://user:pass@host:5432/db")
        == "postgresql+psycopg://user:pass@host:5432/db"
    )
    assert (
        normalize_database_url("postgresql+psycopg://user:pass@host:5432/db")
        == "postgresql+psycopg://user:pass@host:5432/db"
    )
    with pytest.raises(ValueError):
        normalize_database_url("   ")


def test_production_config_requires_persistent_backend_and_strong_secrets():
    strong_secret = "a" * 40

    # Memory backend prohibited in production
    with pytest.raises(ValidationError):
        Settings(app_env="production", storage_backend="memory", session_secret=strong_secret)

    # Postgres requires DATABASE_URL
    with pytest.raises(ValidationError):
        Settings(app_env="production", storage_backend="postgres", database_url="", session_secret=strong_secret)

    # Firestore requires GOOGLE_CLOUD_PROJECT
    with pytest.raises(ValidationError):
        Settings(
            app_env="production",
            storage_backend="firestore",
            google_cloud_project="",
            session_secret=strong_secret,
        )

    # Wildcard CORS prohibited in production
    with pytest.raises(ValidationError):
        Settings(
            app_env="production",
            storage_backend="postgres",
            database_url="postgres://u:p@h:5432/db",
            session_secret=strong_secret,
            cors_origins="*",
        )

    # Disabling cookie_secure prohibited in production
    with pytest.raises(ValidationError):
        Settings(
            app_env="production",
            storage_backend="postgres",
            database_url="postgres://u:p@h:5432/db",
            session_secret=strong_secret,
            cookie_secure=False,
        )

    # Valid Render Postgres production settings succeed
    cfg = Settings(
        app_env="production",
        storage_backend="postgres",
        database_url="postgres://u:p@dpg-internal:5432/reclaim_ai",
        session_secret=strong_secret,
        cors_origins="https://reclaim-ai.vercel.app",
    )
    assert cfg.effective_cookie_secure is True
    assert cfg.cors_origin_list == ["https://reclaim-ai.vercel.app"]


def test_logging_redacts_database_urls():
    redacted = redact_value({"database_url": "postgres://user:supersecret@db.internal:5432/app"})
    assert redacted["database_url"] == "[REDACTED]"

    text_redacted = redact_value("Failed connecting to postgresql+psycopg://reclaim:topsecret@dpg-123/db")
    assert "topsecret" not in text_redacted
    assert "[REDACTED]" in text_redacted


async def test_api_cache_headers_and_payload_size_guard():
    app = build_test_app()
    ac = await open_authed_client(app)
    try:
        resp = await ac.client.get("/api/v1/session")
        assert resp.status_code == 200
        assert "no-store" in resp.headers.get("cache-control", "")
        assert "private" in resp.headers.get("cache-control", "")
        assert "Cookie" in resp.headers.get("vary", "")

        oversized = await ac.client.post(
            "/api/v1/detective/chat",
            content="x" * (1_100_000),
            headers={**ac.csrf_headers, "Content-Type": "application/json"},
        )
        assert oversized.status_code == 413
    finally:
        await ac.client.aclose()
