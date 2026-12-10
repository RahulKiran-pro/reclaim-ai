"""Dashboard aggregation endpoint derived strictly from stored session records."""

from fastapi import APIRouter, Depends

from app.api.deps import AppContainer, get_container, get_current_session
from app.api.v1.investigations import hydrate_investigation
from app.api.v1.matches import hydrate_match
from app.models.domain import SessionRecord
from app.schemas.api import (
    AuditEventResponse,
    DashboardResponse,
    DashboardStats,
    NotificationResponse,
)

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("", response_model=DashboardResponse)
async def get_dashboard(
    session: SessionRecord = Depends(get_current_session),
    container: AppContainer = Depends(get_container),
) -> DashboardResponse:
    reports, _ = await container.repos.reports.list_reports(
        viewer_session_id=session.session_id,
        mine_only=True,
        limit=30,
        offset=0,
    )
    investigations, _ = await container.repos.investigations.list_for_session(session.session_id, limit=10, offset=0)
    matches, matches_total = await container.repos.matches.list_for_session(session.session_id, limit=10, offset=0)
    claims, _ = await container.repos.claims.list_for_session(session.session_id, limit=15, offset=0)
    notifications, _ = await container.repos.notifications.list_for_session(session.session_id, limit=15, offset=0)
    audits, _ = await container.repos.audit_events.list_for_session(session.session_id, limit=20, offset=0)

    my_lost = sum(1 for r in reports if r.report_type == "lost")
    my_found = sum(1 for r in reports if r.report_type == "found")
    active_invs = sum(1 for r in reports if r.status in ("open", "investigating", "matched"))
    pending_claims = sum(1 for c in claims if c.status in ("pending", "under_review", "approved"))
    recovered_count = sum(1 for c in claims if c.status == "recovered")

    hydrated_invs = [
        await hydrate_investigation(inv=inv, viewer_session_id=session.session_id, container=container)
        for inv in investigations[:5]
    ]
    hydrated_matches = [
        await hydrate_match(m, viewer_session_id=session.session_id, container=container) for m in matches[:6]
    ]

    analysis_mode = (
        investigations[0].analysis_mode
        if investigations
        else ("gemini_live" if container.settings.is_gemini_configured else "deterministic_fallback")
    )
    if analysis_mode == "gemini_live":
        provider_status = "live_gemini"
    elif container.settings.is_gemini_configured:
        provider_status = "provider_unavailable"
    else:
        provider_status = "deterministic_fallback"

    return DashboardResponse(
        stats=DashboardStats(
            my_lost_count=my_lost,
            my_found_count=my_found,
            active_investigations_count=active_invs,
            potential_matches_count=matches_total,
            pending_claims_count=pending_claims,
            recovered_items_count=recovered_count,
            analysis_mode=analysis_mode,
            provider_status=provider_status,  # type: ignore[arg-type]
            gemini_configured=container.settings.is_gemini_configured,
        ),
        recent_reports=[r.to_owner() for r in reports[:8]],
        recent_investigations=hydrated_invs,
        top_matches=hydrated_matches,
        recent_claims=[container.claim_service.to_response(c, session.session_id) for c in claims[:8]],
        notifications=[NotificationResponse.model_validate(n.model_dump()) for n in notifications],
        audit_events=[AuditEventResponse.model_validate(a.model_dump()) for a in audits],
    )
