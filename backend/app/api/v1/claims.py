"""Ownership claim submission, verification retries, authorized human review, and recovery endpoints."""

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import AppContainer, get_container, get_current_session, require_csrf_session
from app.core.exceptions import ForbiddenError, NotFoundError
from app.models.domain import SessionRecord
from app.schemas.api import (
    ClaimCreateRequest,
    ClaimRecoverRequest,
    ClaimResponse,
    ClaimReviewRequest,
    ClaimVerifyAttemptRequest,
)

router = APIRouter(prefix="/claims", tags=["Claims & Recovery"])


@router.get("")
async def list_claims(
    limit: int = Query(default=20, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
    session: SessionRecord = Depends(get_current_session),
    container: AppContainer = Depends(get_container),
) -> dict[str, object]:
    rows, total = await container.repos.claims.list_for_session(session.session_id, limit=limit, offset=offset)
    items = [container.claim_service.to_response(c, session.session_id) for c in rows]
    return {"total": total, "limit": limit, "offset": offset, "items": items}


@router.get("/{claim_id}", response_model=ClaimResponse)
async def get_claim(
    claim_id: str,
    session: SessionRecord = Depends(get_current_session),
    container: AppContainer = Depends(get_container),
) -> ClaimResponse:
    claim = await container.repos.claims.get(claim_id)
    if claim is None:
        raise NotFoundError("Claim not found.")
    if claim.claimant_session_id != session.session_id and claim.finder_session_id != session.session_id:
        raise ForbiddenError("You are not authorized to inspect this claim.")
    return container.claim_service.to_response(claim, session.session_id)


@router.post("", response_model=ClaimResponse, status_code=status.HTTP_201_CREATED)
async def submit_claim(
    payload: ClaimCreateRequest,
    session: SessionRecord = Depends(require_csrf_session),
    container: AppContainer = Depends(get_container),
) -> ClaimResponse:
    claim = await container.claim_service.submit_claim(
        session_id=session.session_id,
        payload=payload,
    )
    return container.claim_service.to_response(claim, session.session_id)


@router.post("/{claim_id}/verify", response_model=ClaimResponse)
async def retry_claim_verification(
    claim_id: str,
    payload: ClaimVerifyAttemptRequest,
    session: SessionRecord = Depends(require_csrf_session),
    container: AppContainer = Depends(get_container),
) -> ClaimResponse:
    claim = await container.claim_service.retry_verification(
        claim_id=claim_id,
        session_id=session.session_id,
        payload=payload,
    )
    return container.claim_service.to_response(claim, session.session_id)


@router.post("/{claim_id}/review", response_model=ClaimResponse)
async def review_claim(
    claim_id: str,
    payload: ClaimReviewRequest,
    session: SessionRecord = Depends(require_csrf_session),
    container: AppContainer = Depends(get_container),
) -> ClaimResponse:
    claim = await container.claim_service.review_claim(
        claim_id=claim_id,
        reviewer_session_id=session.session_id,
        payload=payload,
    )
    return container.claim_service.to_response(claim, session.session_id)


@router.post("/{claim_id}/recover", response_model=ClaimResponse)
async def recover_claim(
    claim_id: str,
    payload: ClaimRecoverRequest,
    session: SessionRecord = Depends(require_csrf_session),
    container: AppContainer = Depends(get_container),
) -> ClaimResponse:
    claim = await container.claim_service.confirm_recovery(
        claim_id=claim_id,
        actor_session_id=session.session_id,
        payload=payload,
    )
    return container.claim_service.to_response(claim, session.session_id)
