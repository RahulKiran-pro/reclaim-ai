"""Internal persisted domain models (never serialized directly to public API responses)."""

from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.api import (
    AgentStepTrace,
    AnalysisMode,
    ClaimQuestionEvaluation,
    ClaimStatus,
    ComponentScore,
    ContradictionItem,
    ExtractedEvidence,
    InvestigationStatus,
    OwnerReportResponse,
    PublicReportResponse,
    ReportStatus,
    ReportType,
    VerificationQuestionPublic,
    VerificationQuestionStored,
)


def utc_now() -> datetime:
    return datetime.now(UTC)


class SessionRecord(BaseModel):
    session_id: str
    csrf_token: str
    created_at: datetime = Field(default_factory=utc_now)
    expires_at: datetime
    demo_initialized: bool = False


class MediaRecord(BaseModel):
    media_id: str
    owner_session_id: str
    demo_session_id: str | None = None
    content_type: str
    content_b64: str
    sha256: str
    width: int
    height: int
    created_at: datetime = Field(default_factory=utc_now)


class ReportRecord(BaseModel):
    """Complete internal report record containing both public and private fields."""

    id: str
    owner_session_id: str
    demo_session_id: str | None = None
    report_type: ReportType
    status: ReportStatus = "open"
    title: str
    category: str
    description: str
    brand: str | None = None
    model_name: str | None = None
    primary_color: str | None = None
    secondary_colors: list[str] = Field(default_factory=list)
    material: str | None = None
    shape: str | None = None
    distinctive_features: list[str] = Field(default_factory=list)
    visible_markings: list[str] = Field(default_factory=list)
    condition: str | None = None
    location_text: str
    latitude: float | None = None
    longitude: float | None = None
    event_time: datetime
    media_ids: list[str] = Field(default_factory=list)
    extracted_evidence: ExtractedEvidence | None = None
    analysis_mode: AnalysisMode = "deterministic_fallback"
    embedding_id: str | None = None
    latest_investigation_id: str | None = None
    # Confidential fields - strictly protected from public responses
    confidential_details: str | None = None
    private_contact: str | None = None
    verification_questions: list[VerificationQuestionStored] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    def to_public(self, viewer_session_id: str | None = None) -> PublicReportResponse:
        """Project strictly safe public fields with zero private/secret leakage."""
        return PublicReportResponse(
            id=self.id,
            report_type=self.report_type,
            status=self.status,
            title=self.title,
            category=self.category,
            description=self.description,
            brand=self.brand,
            model_name=self.model_name,
            primary_color=self.primary_color,
            secondary_colors=list(self.secondary_colors),
            material=self.material,
            shape=self.shape,
            distinctive_features=list(self.distinctive_features),
            visible_markings=list(self.visible_markings),
            condition=self.condition,
            location_text=self.location_text,
            event_time=self.event_time,
            media_urls=[f"/api/v1/media/{mid}" for mid in self.media_ids],
            extracted_evidence=self.extracted_evidence,
            analysis_mode=self.analysis_mode,
            verification_questions=[
                VerificationQuestionPublic(question_id=q.question_id, prompt=q.prompt)
                for q in self.verification_questions
            ],
            latest_investigation_id=self.latest_investigation_id,
            is_owner=(viewer_session_id is not None and self.owner_session_id == viewer_session_id),
            is_demo=(self.demo_session_id is not None),
            created_at=self.created_at,
            updated_at=self.updated_at,
        )

    def to_owner(self) -> OwnerReportResponse:
        """Project full owner report including confidential notes (never answer hashes)."""
        public = self.to_public(viewer_session_id=self.owner_session_id)
        return OwnerReportResponse(
            **public.model_dump(),
            confidential_details=self.confidential_details,
            private_contact=self.private_contact,
            latitude=self.latitude,
            longitude=self.longitude,
        )


class EvidenceCacheRecord(BaseModel):
    cache_key: str
    model_identifier: str
    analysis_mode: AnalysisMode
    evidence: ExtractedEvidence
    suggested_title: str | None = None
    suggested_description: str | None = None
    created_at: datetime = Field(default_factory=utc_now)


class EmbeddingRecord(BaseModel):
    id: str
    report_id: str | None = None
    cache_key: str
    model_identifier: str
    embedding_mode: AnalysisMode
    dimensions: int
    vector: list[float]
    created_at: datetime = Field(default_factory=utc_now)


class InvestigationRecord(BaseModel):
    id: str
    owner_session_id: str
    demo_session_id: str | None = None
    source_report_id: str
    source_report_type: ReportType
    status: InvestigationStatus = "queued"
    analysis_mode: AnalysisMode = "deterministic_fallback"
    total_candidates_scanned: int = 0
    matches_found: int = 0
    steps: list[AgentStepTrace] = Field(default_factory=list)
    match_ids: list[str] = Field(default_factory=list)
    started_at: datetime = Field(default_factory=utc_now)
    completed_at: datetime | None = None
    duration_ms: float = 0.0
    error_message: str | None = None


class MatchRecord(BaseModel):
    id: str
    demo_session_id: str | None = None
    investigation_id: str
    lost_report_id: str
    found_report_id: str
    lost_owner_session_id: str
    found_owner_session_id: str
    overall_score: float
    evidence_coverage: float
    semantic_score: float | None = None
    visual_score: float | None = None
    geographical_score: float | None = None
    temporal_score: float | None = None
    distinctive_score: float | None = None
    distance_km: float | None = None
    components: list[ComponentScore] = Field(default_factory=list)
    supporting_evidence: list[str] = Field(default_factory=list)
    contradictory_evidence: list[ContradictionItem] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    explanation: str
    explanation_mode: AnalysisMode = "deterministic_fallback"
    recommended_action: str
    status: Literal["candidate", "claimed", "verified", "rejected", "recovered"] = "candidate"
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class ClaimRecord(BaseModel):
    id: str
    demo_session_id: str | None = None
    match_id: str
    lost_report_id: str
    found_report_id: str
    claimant_session_id: str
    finder_session_id: str
    status: ClaimStatus = "pending"
    claimant_note: str = ""
    attempts_used: int = 1
    max_attempts: int = 3
    automated_verification_passed: bool = False
    question_evaluations: list[ClaimQuestionEvaluation] = Field(default_factory=list)
    review_note: str | None = None
    handoff_note: str | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)
    reviewed_at: datetime | None = None
    recovered_at: datetime | None = None


class NotificationRecord(BaseModel):
    id: str
    session_id: str
    title: str
    message: str
    kind: Literal["match_found", "claim_submitted", "claim_reviewed", "item_recovered", "security_alert"]
    related_id: str | None = None
    read: bool = False
    created_at: datetime = Field(default_factory=utc_now)


class AuditEventRecord(BaseModel):
    id: str
    session_id: str
    event_type: str
    summary: str
    entity_type: str
    entity_id: str
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=utc_now)
