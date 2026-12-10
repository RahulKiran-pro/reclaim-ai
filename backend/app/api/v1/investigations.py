"""Autonomous investigation trigger and persisted workflow trace endpoints."""

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import AppContainer, get_container, get_current_session, require_csrf_session
from app.api.v1.matches import hydrate_match
from app.core.exceptions import ForbiddenError, NotFoundError
from app.models.domain import InvestigationRecord, MatchRecord, SessionRecord
from app.schemas.api import InvestigationCreateRequest, InvestigationResponse

router = APIRouter(prefix="/investigations", tags=["Investigations"])


async def hydrate_investigation(
    *,
    inv: InvestigationRecord,
    matches: list[MatchRecord] | None = None,
    viewer_session_id: str,
    container: AppContainer,
) -> InvestigationResponse:
    resolved_matches = matches
    if resolved_matches is None:
        resolved_matches = []
        for mid in inv.match_ids:
            if m := await container.repos.matches.get(mid):
                resolved_matches.append(m)

    hydrated_matches = [
        await hydrate_match(m, viewer_session_id=viewer_session_id, container=container) for m in resolved_matches
    ]
    return InvestigationResponse(
        id=inv.id,
        source_report_id=inv.source_report_id,
        source_report_type=inv.source_report_type,
        status=inv.status,
        analysis_mode=inv.analysis_mode,
        total_candidates_scanned=inv.total_candidates_scanned,
        matches_found=inv.matches_found,
        steps=inv.steps,
        match_ids=inv.match_ids,
        matches=hydrated_matches,
        started_at=inv.started_at,
        completed_at=inv.completed_at,
        duration_ms=inv.duration_ms,
        error_message=inv.error_message,
    )


@router.get("")
async def list_investigations(
    limit: int = Query(default=20, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
    session: SessionRecord = Depends(get_current_session),
    container: AppContainer = Depends(get_container),
) -> dict[str, object]:
    rows, total = await container.repos.investigations.list_for_session(session.session_id, limit=limit, offset=offset)
    items = [
        await hydrate_investigation(
            inv=inv,
            viewer_session_id=session.session_id,
            container=container,
        )
        for inv in rows
    ]
    return {"total": total, "limit": limit, "offset": offset, "items": items}


@router.post("", response_model=InvestigationResponse, status_code=status.HTTP_201_CREATED)
async def trigger_investigation(
    payload: InvestigationCreateRequest,
    session: SessionRecord = Depends(require_csrf_session),
    container: AppContainer = Depends(get_container),
) -> InvestigationResponse:
    report = await container.repos.reports.get(payload.report_id)
    if report is None:
        raise NotFoundError("Report not found.")
    if report.owner_session_id != session.session_id:
        raise ForbiddenError("Only the report owner can trigger or re-run its investigation.")

    await container.rate_limiter.check_and_increment(
        key=f"investigation_run:{session.session_id}",
        limit=30,
        window_seconds=300,
    )
    inv, matches = await container.orchestrator.run_investigation(
        report_id=report.id,
        max_candidates=payload.max_candidates,
    )
    return await hydrate_investigation(
        inv=inv,
        matches=matches,
        viewer_session_id=session.session_id,
        container=container,
    )


@router.get("/{investigation_id}", response_model=InvestigationResponse)
async def get_investigation(
    investigation_id: str,
    session: SessionRecord = Depends(get_current_session),
    container: AppContainer = Depends(get_container),
) -> InvestigationResponse:
    inv = await container.repos.investigations.get(investigation_id)
    if inv is None:
        raise NotFoundError("Investigation not found.")
    if inv.owner_session_id != session.session_id and inv.demo_session_id != session.session_id:
        raise ForbiddenError("You are not authorized to view this investigation.")
    return await hydrate_investigation(
        inv=inv,
        viewer_session_id=session.session_id,
        container=container,
    )
