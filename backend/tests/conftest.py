"""Shared pytest fixtures for unit, integration, and security tests."""

import io
from collections.abc import AsyncIterator
from dataclasses import dataclass

import pytest
from app.core.config import Settings
from app.main import create_app
from app.repositories.memory import create_memory_repositories
from app.services.ai.base import AIProvider
from httpx import ASGITransport, AsyncClient
from PIL import Image


def make_test_image_bytes(
    *,
    fmt: str = "JPEG",
    size: tuple[int, int] = (120, 120),
    color: tuple[int, int, int] = (20, 25, 35),
) -> bytes:
    img = Image.new("RGB", size, color)
    buf = io.BytesIO()
    img.save(buf, format=fmt)
    return buf.getvalue()


@dataclass
class AuthedClient:
    client: AsyncClient
    session_id: str
    csrf_token: str

    @property
    def csrf_headers(self) -> dict[str, str]:
        return {"X-CSRF-Token": self.csrf_token}


def build_test_app(*, ai_provider: AIProvider | None = None):
    settings = Settings(
        app_env="test",
        storage_backend="memory",
        session_secret="test-session-secret-with-more-than-32-characters",
        gemini_api_key="",
        max_verification_attempts_per_claim=3,
        max_verification_failures_window=4,
    )
    repos = create_memory_repositories()
    return create_app(settings, repos=repos, ai_provider=ai_provider)


@pytest.fixture
def app():
    return build_test_app()


async def open_authed_client(app) -> AuthedClient:
    client = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    resp = await client.post("/api/v1/session")
    assert resp.status_code == 200
    data = resp.json()
    return AuthedClient(
        client=client,
        session_id=data["session_id"],
        csrf_token=data["csrf_token"],
    )


@pytest.fixture
async def authed_client(app) -> AsyncIterator[AuthedClient]:
    ac = await open_authed_client(app)
    try:
        yield ac
    finally:
        await ac.client.aclose()
