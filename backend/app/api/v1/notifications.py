"""Notification endpoints."""

from fastapi import APIRouter, Depends, Query

from app.api.deps import AppContainer, get_container, get_current_session, require_csrf_session
from app.core.exceptions import NotFoundError
from app.models.domain import SessionRecord
from app.schemas.api import NotificationResponse

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get("")
async def list_notifications(
    limit: int = Query(default=25, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
    session: SessionRecord = Depends(get_current_session),
    container: AppContainer = Depends(get_container),
) -> dict[str, object]:
    rows, total = await container.repos.notifications.list_for_session(session.session_id, limit=limit, offset=offset)
    items = [NotificationResponse.model_validate(n.model_dump()) for n in rows]
    unread_count = sum(1 for n in rows if not n.read)
    return {
        "total": total,
        "unread_count": unread_count,
        "limit": limit,
        "offset": offset,
        "items": items,
    }


@router.post("/{notification_id}/read", response_model=NotificationResponse)
async def mark_notification_read(
    notification_id: str,
    session: SessionRecord = Depends(require_csrf_session),
    container: AppContainer = Depends(get_container),
) -> NotificationResponse:
    updated = await container.repos.notifications.mark_read(notification_id, session.session_id)
    if updated is None:
        raise NotFoundError("Notification not found.")
    return NotificationResponse.model_validate(updated.model_dump())
