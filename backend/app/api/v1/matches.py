"""Match retrieval endpoints with strict session authorization and report hydration."""

from fastapi import APIRouter, Depends, Query

from app.api.deps import AppContainer, get_container, get_current_session
from app.core.exceptions import ForbiddenError, NotFoundError
from app.models.domain import MatchRecord, SessionRecord
from app.schemas.api import MatchResponse

router = APIRouter(prefix="/matches", tags=["Matches"])


async def hydrate_match(
    match: MatchRecord,
    *,
    viewer_session_id: str,
    container: AppContainer,
) -> MatchResponse:
    lost = await container.repos.reports.get(match.lost_report_id)
    found = await container.repos.reports.get(match.found_report_id)
    return MatchResponse(
        id=match.id,
        lost_report_id=match.lost_report_id,
        found_report_id=match.found_report_id,
        investigation_id=match.investigation_id,
        overall_score=match.overall_score,
        evidence_coverage=match.evidence_coverage,
        semantic_score=match.semantic_score,
        visual_score=match.visual_score,
        geographical_score=match.geographical_score,
        temporal_score=match.temporal_score,
        distinctive_score=match.distinctive_score,
        distance_km=match.distance_km,
        components=match.components,
        supporting_evidence=match.supporting_evidence,
        contradictory_evidence=match.contradictory_evidence,
        missing_information=match.missing_information,
        explanation=match.explanation,
        explanation_mode=match.explanation_mode,
        recommended_action=match.recommended_action,
        status=match.status,
        lost_report=lost.to_public(viewer_session_id) if lost else None,
        found_report=found.to_public(viewer_session_id) if found else None,
        created_at=match.created_at,
        updated_at=match.updated_at,
    )


def _is_match_authorized(match: MatchRecord, session_id: str) -> bool:
    if match.demo_session_id is not None:
        return match.demo_session_id == session_id
    return match.lost_owner_session_id == session_id or match.found_owner_session_id == session_id


@router.get("")
async def list_matches(
    report_id: str | None = Query(default=None),
    min_score: float | None = Query(default=None, ge=0.0, le=1.0),
    limit: int = Query(default=20, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
    session: SessionRecord = Depends(get_current_session),
    container: AppContainer = Depends(get_container),
) -> dict[str, object]:
    rows, total = await container.repos.matches.list_for_session(
        session.session_id,
        report_id=report_id,
        min_score=min_score,
        limit=limit,
        offset=offset,
    )
    items = [await hydrate_match(m, viewer_session_id=session.session_id, container=container) for m in rows]
    return {"total": total, "limit": limit, "offset": offset, "items": items}


@router.get("/{match_id}", response_model=MatchResponse)
async def get_match(
    match_id: str,
    session: SessionRecord = Depends(get_current_session),
    container: AppContainer = Depends(get_container),
) -> MatchResponse:
    match = await container.repos.matches.get(match_id)
    if match is None:
        raise NotFoundError("Match not found.")
    if not _is_match_authorized(match, session.session_id):
        raise ForbiddenError("You are not authorized to view this match.")
    return await hydrate_match(match, viewer_session_id=session.session_id, container=container)
