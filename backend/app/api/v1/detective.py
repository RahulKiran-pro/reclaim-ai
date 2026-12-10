"""Reclaim Detective conversational AI endpoint."""

from fastapi import APIRouter, Depends

from app.api.deps import AppContainer, get_container, require_csrf_session
from app.models.domain import SessionRecord
from app.schemas.api import DetectiveChatRequest, DetectiveChatResponse

router = APIRouter(prefix="/detective", tags=["AI Detective"])


@router.post("/chat", response_model=DetectiveChatResponse)
async def detective_chat(
    payload: DetectiveChatRequest,
    session: SessionRecord = Depends(require_csrf_session),
    container: AppContainer = Depends(get_container),
) -> DetectiveChatResponse:
    await container.rate_limiter.check_and_increment(
        key=f"detective_chat:{session.session_id}",
        limit=40,
        window_seconds=300,
    )
    return await container.detective_service.chat(
        session_id=session.session_id,
        payload=payload,
    )
