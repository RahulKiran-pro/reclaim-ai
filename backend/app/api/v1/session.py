"""Session lifecycle and data-deletion endpoints."""

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Request, Response

from app.api.deps import (
    CSRF_COOKIE_NAME,
    SESSION_COOKIE_NAME,
    AppContainer,
    get_container,
    get_current_session,
    require_csrf_session,
)
from app.core.exceptions import UnauthorizedError
from app.core.security import (
    create_signed_session_token,
    generate_csrf_token,
    generate_session_id,
    verify_signed_session_token,
)
from app.models.domain import SessionRecord
from app.schemas.api import SessionInfoResponse

router = APIRouter(prefix="/session", tags=["Session"])


def _provider_status(container: AppContainer) -> str:
    return "live_gemini" if container.settings.is_gemini_configured else "deterministic_fallback"


def _set_session_cookies(
    response: Response,
    *,
    session: SessionRecord,
    container: AppContainer,
) -> None:
    signed = create_signed_session_token(
        session_id=session.session_id,
        csrf_token=session.csrf_token,
        secret=container.settings.session_secret,
        ttl_hours=container.settings.session_ttl_hours,
    )
    max_age = container.settings.session_ttl_hours * 3600
    secure = container.settings.effective_cookie_secure
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=signed,
        httponly=True,
        secure=secure,
        samesite="lax",
        max_age=max_age,
        path="/",
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=session.csrf_token,
        httponly=False,
        secure=secure,
        samesite="lax",
        max_age=max_age,
        path="/",
    )


@router.post("", response_model=SessionInfoResponse)
async def create_or_resume_session(
    request: Request,
    response: Response,
    container: AppContainer = Depends(get_container),
) -> SessionInfoResponse:
    """Create an isolated signed guest session or resume an existing valid one."""
    raw_cookie = request.cookies.get(SESSION_COOKIE_NAME)
    if raw_cookie:
        try:
            parsed = verify_signed_session_token(raw_cookie, container.settings.session_secret)
            existing = await container.repos.sessions.get(parsed.session_id)
            if existing and existing.expires_at > datetime.now(UTC):
                _set_session_cookies(response, session=existing, container=container)
                return SessionInfoResponse(
                    session_id=existing.session_id,
                    csrf_token=existing.csrf_token,
                    expires_at=existing.expires_at,
                    demo_initialized=existing.demo_initialized,
                    gemini_configured=container.settings.is_gemini_configured,
                    provider_status=_provider_status(container),  # type: ignore[arg-type]
                    storage_backend=container.repos.backend_name,
                )
        except UnauthorizedError:
            pass

    now = datetime.now(UTC)
    session = SessionRecord(
        session_id=generate_session_id(),
        csrf_token=generate_csrf_token(),
        created_at=now,
        expires_at=now + timedelta(hours=container.settings.session_ttl_hours),
        demo_initialized=False,
    )
    await container.repos.sessions.create(session)
    _set_session_cookies(response, session=session, container=container)

    return SessionInfoResponse(
        session_id=session.session_id,
        csrf_token=session.csrf_token,
        expires_at=session.expires_at,
        demo_initialized=session.demo_initialized,
        gemini_configured=container.settings.is_gemini_configured,
        provider_status=_provider_status(container),  # type: ignore[arg-type]
        storage_backend=container.repos.backend_name,
    )


@router.get("", response_model=SessionInfoResponse)
async def get_session_info(
    session: SessionRecord = Depends(get_current_session),
    container: AppContainer = Depends(get_container),
) -> SessionInfoResponse:
    return SessionInfoResponse(
        session_id=session.session_id,
        csrf_token=session.csrf_token,
        expires_at=session.expires_at,
        demo_initialized=session.demo_initialized,
        gemini_configured=container.settings.is_gemini_configured,
        provider_status=_provider_status(container),  # type: ignore[arg-type]
        storage_backend=container.repos.backend_name,
    )


@router.delete("/data")
async def delete_session_data(
    response: Response,
    session: SessionRecord = Depends(require_csrf_session),
    container: AppContainer = Depends(get_container),
) -> dict[str, object]:
    """Delete all reports, matches, claims, media, investigations, notifications, and logs for this session."""
    deleted_reports = await container.repos.reports.delete_by_session(session.session_id)
    deleted_matches = await container.repos.matches.delete_by_report_ids(set(deleted_reports))
    deleted_claims = await container.repos.claims.delete_by_session(session.session_id)
    deleted_invs = await container.repos.investigations.delete_by_session(session.session_id)
    deleted_media = await container.repos.media.delete_by_session(session.session_id)
    deleted_notifs = await container.repos.notifications.delete_by_session(session.session_id)
    deleted_audits = await container.repos.audit_events.delete_by_session(session.session_id)
    await container.repos.sessions.delete(session.session_id)

    response.delete_cookie(SESSION_COOKIE_NAME, path="/")
    response.delete_cookie(CSRF_COOKIE_NAME, path="/")
    return {
        "deleted": True,
        "counts": {
            "reports": len(deleted_reports),
            "matches": deleted_matches,
            "claims": deleted_claims,
            "investigations": deleted_invs,
            "media": deleted_media,
            "notifications": deleted_notifs,
            "audit_events": deleted_audits,
        },
    }
