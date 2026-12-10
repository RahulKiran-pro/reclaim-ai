"""Safe image upload, media serving, and multimodal evidence analysis endpoints."""

import base64
import uuid

from fastapi import APIRouter, Depends, File, Form, Response, UploadFile, status

from app.api.deps import AppContainer, get_container, get_current_session, require_csrf_session
from app.core.exceptions import ForbiddenError, NotFoundError, ValidationAppError
from app.core.security import sanitize_and_reencode_image, sanitize_untrusted_text
from app.models.domain import MediaRecord, SessionRecord
from app.schemas.api import EvidenceAnalysisResult, MediaUploadResponse
from app.services.ai.base import ImagePayload

router = APIRouter(tags=["Media & Analysis"])


@router.post("/media", response_model=MediaUploadResponse, status_code=status.HTTP_201_CREATED)
async def upload_media(
    file: UploadFile = File(...),
    session: SessionRecord = Depends(require_csrf_session),
    container: AppContainer = Depends(get_container),
) -> MediaUploadResponse:
    """Validate, strip EXIF/metadata, re-encode, and store an uploaded photograph."""
    await container.rate_limiter.check_and_increment(
        key=f"media_upload:{session.session_id}",
        limit=30,
        window_seconds=300,
    )
    raw = await file.read(container.settings.max_upload_bytes + 1)
    if len(raw) > container.settings.max_upload_bytes:
        raise ValidationAppError(f"Image exceeds maximum allowed size of {container.settings.max_upload_mb} MB.")
    sanitized = sanitize_and_reencode_image(
        raw,
        max_upload_bytes=container.settings.max_upload_bytes,
        max_image_pixels=container.settings.max_image_pixels,
    )
    media_id = f"med_{uuid.uuid4().hex[:14]}"
    record = MediaRecord(
        media_id=media_id,
        owner_session_id=session.session_id,
        content_type=sanitized.content_type,
        content_b64=base64.b64encode(sanitized.content).decode("ascii"),
        sha256=sanitized.sha256,
        width=sanitized.width,
        height=sanitized.height,
    )
    await container.repos.media.create(record)
    return MediaUploadResponse(
        media_id=media_id,
        media_url=f"/api/v1/media/{media_id}",
        content_type=sanitized.content_type,
        width=sanitized.width,
        height=sanitized.height,
        sha256=sanitized.sha256,
    )


@router.get("/media/{media_id}")
async def get_media(
    media_id: str,
    session: SessionRecord = Depends(get_current_session),
    container: AppContainer = Depends(get_container),
) -> Response:
    """Serve sanitized image bytes respecting demo session isolation."""
    record = await container.repos.media.get(media_id)
    if record is None:
        raise NotFoundError("Media asset not found.")
    if record.demo_session_id is not None and record.demo_session_id != session.session_id:
        raise ForbiddenError("Access denied for isolated demo media.")
    content = base64.b64decode(record.content_b64)
    return Response(
        content=content,
        media_type=record.content_type,
        headers={
            "Cache-Control": "private, max-age=3600",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post("/analysis", response_model=EvidenceAnalysisResult)
async def analyze_item_evidence(
    title: str = Form(default=""),
    description: str = Form(default=""),
    category_hint: str | None = Form(default=None),
    media_ids: str = Form(default=""),
    images: list[UploadFile] = File(default=[]),
    session: SessionRecord = Depends(require_csrf_session),
    container: AppContainer = Depends(get_container),
) -> EvidenceAnalysisResult:
    """Analyze text and optional uploaded or stored photographs to extract structured evidence."""
    await container.rate_limiter.check_and_increment(
        key=f"ai_analysis:{session.session_id}",
        limit=25,
        window_seconds=300,
    )

    safe_title = sanitize_untrusted_text(title, max_length=200)
    safe_desc = sanitize_untrusted_text(description, max_length=2000)
    if not safe_title and not safe_desc and not images and not media_ids.strip():
        raise ValidationAppError("Provide a description, title, or at least one image to analyze.")

    payloads: list[ImagePayload] = []
    for mid in [m.strip() for m in media_ids.split(",") if m.strip()][: container.settings.max_images_per_report]:
        rec = await container.repos.media.get(mid)
        if rec and (rec.owner_session_id == session.session_id or rec.demo_session_id == session.session_id):
            payloads.append(
                ImagePayload(
                    content=base64.b64decode(rec.content_b64),
                    content_type=rec.content_type,
                    sha256=rec.sha256,
                )
            )

    for up in images[: container.settings.max_images_per_report]:
        raw = await up.read(container.settings.max_upload_bytes + 1)
        if not raw:
            continue
        sanitized = sanitize_and_reencode_image(
            raw,
            max_upload_bytes=container.settings.max_upload_bytes,
            max_image_pixels=container.settings.max_image_pixels,
        )
        payloads.append(
            ImagePayload(
                content=sanitized.content,
                content_type=sanitized.content_type,
                sha256=sanitized.sha256,
            )
        )

    return await container.ai_service.analyze_evidence(
        title=safe_title,
        description=safe_desc,
        category_hint=category_hint,
        images=payloads,
    )
