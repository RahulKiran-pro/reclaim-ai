"""Genuine event-driven notification and audit trail helpers."""

import uuid
from typing import Any, Literal

from app.models.domain import AuditEventRecord, NotificationRecord
from app.repositories.base import AuditEventRepository, NotificationRepository


class NotificationService:
    """Emits persisted notifications and audit events strictly from actual app activity."""

    def __init__(
        self,
        notifications: NotificationRepository,
        audit_events: AuditEventRepository,
    ) -> None:
        self._notifications = notifications
        self._audit = audit_events

    async def notify(
        self,
        *,
        session_id: str,
        title: str,
        message: str,
        kind: Literal[
            "match_found",
            "claim_submitted",
            "claim_reviewed",
            "item_recovered",
            "security_alert",
        ],
        related_id: str | None = None,
    ) -> NotificationRecord:
        record = NotificationRecord(
            id=f"notif_{uuid.uuid4().hex[:16]}",
            session_id=session_id,
            title=title,
            message=message,
            kind=kind,
            related_id=related_id,
        )
        return await self._notifications.create(record)

    async def record_audit(
        self,
        *,
        session_id: str,
        event_type: str,
        summary: str,
        entity_type: str,
        entity_id: str,
        metadata: dict[str, Any] | None = None,
    ) -> AuditEventRecord:
        record = AuditEventRecord(
            id=f"audit_{uuid.uuid4().hex[:16]}",
            session_id=session_id,
            event_type=event_type,
            summary=summary,
            entity_type=entity_type,
            entity_id=entity_id,
            metadata=metadata or {},
        )
        return await self._audit.create(record)
