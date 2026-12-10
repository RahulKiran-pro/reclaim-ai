"""Dependency injection container and authentication/CSRF guards."""

import hmac
from dataclasses import dataclass
from datetime import UTC, datetime

from fastapi import Depends, Header, Request
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.config import Settings, get_settings
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.rate_limit import RateLimiter
from app.core.security import verify_signed_session_token
from app.db.session import create_db_engine, create_session_factory
from app.models.domain import SessionRecord
from app.repositories.base import RepositoryRegistry
from app.repositories.firestore import create_firestore_repositories
from app.repositories.memory import create_memory_repositories
from app.repositories.postgres import create_postgres_repositories
from app.services.ai.base import AIProvider
from app.services.ai.fallback_provider import FallbackAIProvider
from app.services.ai.gemini_provider import GeminiAIProvider
from app.services.ai.service import AIService
from app.services.demo.seeder import DemoSeederService
from app.services.detective.assistant import ReclaimDetectiveService
from app.services.investigation.orchestrator import InvestigationOrchestrator
from app.services.notifications.notification_service import NotificationService
from app.services.verification.claim_service import ClaimVerificationService

SESSION_COOKIE_NAME = "reclaim_session"
CSRF_COOKIE_NAME = "reclaim_csrf"


@dataclass
class AppContainer:
    """Application-scoped dependency graph instantiated once at startup (or overridden in tests)."""

    settings: Settings
    repos: RepositoryRegistry
    rate_limiter: RateLimiter
    ai_provider: AIProvider
    ai_service: AIService
    notifications: NotificationService
    orchestrator: InvestigationOrchestrator
    claim_service: ClaimVerificationService
    detective_service: ReclaimDetectiveService
    demo_seeder: DemoSeederService
    db_engine: AsyncEngine | None = None


def build_container(
    settings: Settings | None = None,
    *,
    repos: RepositoryRegistry | None = None,
    ai_provider: AIProvider | None = None,
    db_engine: AsyncEngine | None = None,
) -> AppContainer:
    cfg = settings or get_settings()
    engine = db_engine
    if repos is None:
        if cfg.storage_backend == "firestore":
            repos = create_firestore_repositories(cfg.google_cloud_project, cfg.firestore_database)
        elif cfg.storage_backend == "postgres":
            if not cfg.database_url.strip():
                raise RuntimeError("DATABASE_URL must be configured when STORAGE_BACKEND=postgres.")
            engine = create_db_engine(
                cfg.database_url,
                pool_size=cfg.db_pool_size,
                max_overflow=cfg.db_max_overflow,
                pool_recycle=cfg.db_pool_recycle,
                echo=cfg.db_echo,
            )
            session_factory = create_session_factory(engine)
            repos, engine = create_postgres_repositories(engine, session_factory)
        else:
            if cfg.app_env == "production":
                raise RuntimeError("Memory storage backend is prohibited in production.")
            repos = create_memory_repositories()

    limiter = RateLimiter(repos.rate_limits)
    provider: AIProvider = ai_provider or (GeminiAIProvider(cfg) if cfg.is_gemini_configured else FallbackAIProvider())
    ai_service = AIService(
        provider=provider,
        evidence_cache=repos.evidence_cache,
        embeddings=repos.embeddings,
        settings=cfg,
    )
    notifications = NotificationService(repos.notifications, repos.audit_events)
    orchestrator = InvestigationOrchestrator(
        repos=repos,
        ai_service=ai_service,
        notifications=notifications,
        settings=cfg,
    )
    claim_service = ClaimVerificationService(
        repos=repos,
        rate_limiter=limiter,
        notifications=notifications,
        settings=cfg,
    )
    detective_service = ReclaimDetectiveService(repos=repos, ai_service=ai_service)
    demo_seeder = DemoSeederService(
        repos=repos,
        ai_service=ai_service,
        orchestrator=orchestrator,
        claim_service=claim_service,
        notifications=notifications,
    )
    return AppContainer(
        settings=cfg,
        repos=repos,
        rate_limiter=limiter,
        ai_provider=provider,
        ai_service=ai_service,
        notifications=notifications,
        orchestrator=orchestrator,
        claim_service=claim_service,
        detective_service=detective_service,
        demo_seeder=demo_seeder,
        db_engine=engine,
    )


def get_container(request: Request) -> AppContainer:
    return request.app.state.container


async def get_current_session(
    request: Request,
    container: AppContainer = Depends(get_container),
) -> SessionRecord:
    raw_cookie = request.cookies.get(SESSION_COOKIE_NAME)
    if not raw_cookie:
        raise UnauthorizedError("Missing session cookie. Initialize a session first.")

    token_data = verify_signed_session_token(raw_cookie, container.settings.session_secret)
    session = await container.repos.sessions.get(token_data.session_id)
    if session is None:
        # Recover persisted session record if server restarted with valid signed cookie in dev,
        # or reject in production if missing from Firestore.
        if container.settings.app_env == "production":
            raise UnauthorizedError("Session no longer exists.")
        session = SessionRecord(
            session_id=token_data.session_id,
            csrf_token=token_data.csrf_token,
            expires_at=token_data.expires_at,
        )
        await container.repos.sessions.create(session)

    if session.expires_at <= datetime.now(UTC):
        raise UnauthorizedError("Session expired. Please start a new session.")
    request.state.session_id = session.session_id
    return session


async def require_csrf_session(
    request: Request,
    x_csrf_token: str | None = Header(default=None, alias="X-CSRF-Token"),
    session: SessionRecord = Depends(get_current_session),
) -> SessionRecord:
    if request.method in ("POST", "PUT", "PATCH", "DELETE") and (
        not x_csrf_token or not hmac.compare_digest(x_csrf_token, session.csrf_token)
    ):
        raise ForbiddenError("Invalid or missing CSRF token.")
    return session
