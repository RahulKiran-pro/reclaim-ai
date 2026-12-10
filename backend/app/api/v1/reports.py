"""Lost and found report CRUD endpoints with strict public/private data separation."""

import base64
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import AppContainer, get_container, get_current_session, require_csrf_session
from app.core.exceptions import ForbiddenError, NotFoundError, ValidationAppError
from app.core.security import hash_verification_answer, sanitize_untrusted_text
from app.models.domain import ReportRecord, SessionRecord
from app.schemas.api import (
    OwnerReportResponse,
    PublicReportResponse,
    ReportCreatedEnvelope,
    ReportCreateRequest,
    ReportStatus,
    ReportType,
    VerificationQuestionStored,
)
from app.services.ai.base import ImagePayload

router = APIRouter(prefix="/reports", tags=["Reports"])


@router.get("")
async def list_reports(
    report_type: ReportType | None = Query(default=None),
    category: str | None = Query(default=None),
    report_status: ReportStatus | None = Query(default=None, alias="status"),
    mine_only: bool = Query(default=False),
    limit: int = Query(default=20, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
    session: SessionRecord = Depends(get_current_session),
    container: AppContainer = Depends(get_container),
) -> dict[str, object]:
    """List paginated reports using strict public projection (or owner projection when mine_only=true)."""
    rows, total = await container.repos.reports.list_reports(
        viewer_session_id=session.session_id,
        report_type=report_type,
        category=category,
        status=report_status,
        mine_only=mine_only,
        include_demo=True,
        limit=limit,
        offset=offset,
    )
    items = [
        r.to_owner() if r.owner_session_id == session.session_id else r.to_public(session.session_id) for r in rows
    ]
    return {"total": total, "limit": limit, "offset": offset, "items": items}


@router.post("", response_model=ReportCreatedEnvelope, status_code=status.HTTP_201_CREATED)
async def create_report(
    payload: ReportCreateRequest,
    session: SessionRecord = Depends(require_csrf_session),
    container: AppContainer = Depends(get_container),
) -> ReportCreatedEnvelope:
    """Create a lost or found report, extract evidence, and automatically run investigation."""
    await container.rate_limiter.check_and_increment(
        key=f"report_create:{session.session_id}",
        limit=30,
        window_seconds=600,
    )

    if payload.report_type == "found" and not payload.verification_questions:
        raise ValidationAppError(
            "Found reports must configure at least one undisclosed ownership verification question."
        )

    # Validate referenced media belongs to caller
    validated_media_ids: list[str] = []
    image_payloads: list[ImagePayload] = []
    for mid in payload.media_ids[: container.settings.max_images_per_report]:
        media = await container.repos.media.get(mid)
        if media is None or media.owner_session_id != session.session_id:
            raise ForbiddenError("Referenced media asset does not belong to this session.")
        validated_media_ids.append(mid)
        image_payloads.append(
            ImagePayload(
                content=base64.b64decode(media.content_b64),
                content_type=media.content_type,
                sha256=media.sha256,
            )
        )

    safe_title = sanitize_untrusted_text(payload.title, max_length=140)
    safe_desc = sanitize_untrusted_text(payload.description, max_length=2000)
    safe_cat = sanitize_untrusted_text(payload.category, max_length=64).lower()

    # Run cached multimodal/text evidence extraction (without sending confidential secrets!)
    analysis = await container.ai_service.analyze_evidence(
        title=safe_title,
        description=safe_desc,
        category_hint=safe_cat,
        images=image_payloads,
    )
    ev = analysis.evidence

    stored_questions = [
        VerificationQuestionStored(
            question_id=f"q_{uuid.uuid4().hex[:10]}",
            prompt=sanitize_untrusted_text(q.prompt, max_length=240),
            answer_hash=hash_verification_answer(q.expected_answer),
        )
        for q in payload.verification_questions
    ]

    now = datetime.now(UTC)
    report = ReportRecord(
        id=f"rep_{uuid.uuid4().hex[:14]}",
        owner_session_id=session.session_id,
        demo_session_id=None,
        report_type=payload.report_type,
        status="open",
        title=safe_title,
        category=safe_cat or ev.category,
        description=safe_desc,
        brand=sanitize_untrusted_text(payload.brand, max_length=80) if payload.brand else ev.brand,
        model_name=(sanitize_untrusted_text(payload.model_name, max_length=80) if payload.model_name else ev.model),
        primary_color=(
            sanitize_untrusted_text(payload.primary_color, max_length=40).lower()
            if payload.primary_color
            else ev.primary_color
        ),
        secondary_colors=[
            sanitize_untrusted_text(c, max_length=40).lower() for c in (payload.secondary_colors or ev.secondary_colors)
        ],
        material=(
            sanitize_untrusted_text(payload.material, max_length=60).lower() if payload.material else ev.material
        ),
        shape=(sanitize_untrusted_text(payload.shape, max_length=60).lower() if payload.shape else ev.shape),
        distinctive_features=[
            sanitize_untrusted_text(f, max_length=120)
            for f in (payload.distinctive_features or ev.distinctive_features)
        ],
        visible_markings=[
            sanitize_untrusted_text(m, max_length=120) for m in (payload.visible_markings or ev.visible_markings)
        ],
        condition=(
            sanitize_untrusted_text(payload.condition, max_length=60).lower() if payload.condition else ev.condition
        ),
        location_text=sanitize_untrusted_text(payload.location_text, max_length=180),
        latitude=payload.latitude,
        longitude=payload.longitude,
        event_time=payload.event_time,
        media_ids=validated_media_ids,
        extracted_evidence=ev,
        analysis_mode=analysis.analysis_mode,
        confidential_details=(
            sanitize_untrusted_text(payload.confidential_details, max_length=1000)
            if payload.confidential_details
            else None
        ),
        private_contact=(
            sanitize_untrusted_text(payload.private_contact, max_length=240) if payload.private_contact else None
        ),
        verification_questions=stored_questions,
        created_at=now,
        updated_at=now,
    )
    await container.repos.reports.create(report)
    await container.notifications.record_audit(
        session_id=session.session_id,
        event_type=f"{report.report_type}_report_created",
        summary=f"Created {report.report_type} report '{report.title}' ({report.id}).",
        entity_type="report",
        entity_id=report.id,
    )

    inv_response = None
    if payload.auto_investigate:
        inv, matches = await container.orchestrator.run_investigation(report_id=report.id)
        updated_report = await container.repos.reports.get(report.id) or report
        from app.api.v1.investigations import hydrate_investigation

        inv_response = await hydrate_investigation(
            inv=inv,
            matches=matches,
            viewer_session_id=session.session_id,
            container=container,
        )
        report = updated_report

    return ReportCreatedEnvelope(report=report.to_owner(), investigation=inv_response)


@router.get("/{report_id}", response_model=OwnerReportResponse | PublicReportResponse)
async def get_report(
    report_id: str,
    session: SessionRecord = Depends(get_current_session),
    container: AppContainer = Depends(get_container),
) -> OwnerReportResponse | PublicReportResponse:
    """Return owner details to owner, or strictly sanitized public projection to others."""
    report = await container.repos.reports.get(report_id)
    if report is None:
        raise NotFoundError("Report not found.")
    if report.demo_session_id is not None and report.demo_session_id != session.session_id:
        raise ForbiddenError("Cannot access a report belonging to another isolated demo session.")
    if report.owner_session_id == session.session_id:
        return report.to_owner()
    return report.to_public(session.session_id)


@router.patch("/{report_id}/close", response_model=OwnerReportResponse)
async def close_report(
    report_id: str,
    session: SessionRecord = Depends(require_csrf_session),
    container: AppContainer = Depends(get_container),
) -> OwnerReportResponse:
    report = await container.repos.reports.get(report_id)
    if report is None:
        raise NotFoundError("Report not found.")
    if report.owner_session_id != session.session_id:
        raise ForbiddenError("Only the owner can close this report.")
    updated = await container.repos.reports.update(
        report.model_copy(update={"status": "closed", "updated_at": datetime.now(UTC)})
    )
    await container.notifications.record_audit(
        session_id=session.session_id,
        event_type="report_closed",
        summary=f"Closed report '{updated.title}'.",
        entity_type="report",
        entity_id=updated.id,
    )
    return updated.to_owner()


@router.delete("/{report_id}")
async def delete_report(
    report_id: str,
    session: SessionRecord = Depends(require_csrf_session),
    container: AppContainer = Depends(get_container),
) -> dict[str, object]:
    report = await container.repos.reports.get(report_id)
    if report is None:
        raise NotFoundError("Report not found.")
    if report.owner_session_id != session.session_id:
        raise ForbiddenError("Only the owner can delete this report.")
    await container.repos.reports.delete(report_id)
    removed_matches = await container.repos.matches.delete_by_report_ids({report_id})
    await container.notifications.record_audit(
        session_id=session.session_id,
        event_type="report_deleted",
        summary=f"Deleted report '{report.title}' ({report.id}).",
        entity_type="report",
        entity_id=report.id,
    )
    return {"deleted": True, "report_id": report_id, "removed_matches": removed_matches}
