"""Strict Pydantic schemas for AI extraction, reports, investigations, matches, claims, and detective chat."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

ReportType = Literal["lost", "found"]
ReportStatus = Literal["open", "investigating", "matched", "recovered", "closed"]
AnalysisMode = Literal["gemini_live", "deterministic_fallback"]
ProviderStatus = Literal["live_gemini", "deterministic_fallback", "provider_unavailable"]
ClaimStatus = Literal["pending", "under_review", "approved", "rejected", "recovered"]
InvestigationStatus = Literal["queued", "running", "completed", "failed"]


class ExtractedEvidence(BaseModel):
    """Structured multimodal evidence extracted from text and/or images."""

    category: str = Field(min_length=1, max_length=64)
    brand: str | None = Field(default=None, max_length=80)
    model: str | None = Field(default=None, max_length=80)
    primary_color: str | None = Field(default=None, max_length=40)
    secondary_colors: list[str] = Field(default_factory=list, max_length=6)
    material: str | None = Field(default=None, max_length=60)
    shape: str | None = Field(default=None, max_length=60)
    distinctive_features: list[str] = Field(default_factory=list, max_length=12)
    visible_markings: list[str] = Field(default_factory=list, max_length=12)
    condition: str | None = Field(default=None, max_length=60)
    uncertain_attributes: list[str] = Field(default_factory=list, max_length=12)


class EvidenceAnalysisResult(BaseModel):
    """Full evidence extraction result including provenance and caching metadata."""

    evidence: ExtractedEvidence
    suggested_title: str | None = None
    suggested_description: str | None = None
    analysis_mode: AnalysisMode
    provider_status: ProviderStatus = "deterministic_fallback"
    model_identifier: str
    cached: bool = False
    provider_warning: str | None = None
    input_hash: str


class VerificationQuestionInput(BaseModel):
    """Input when a finder configures an undisclosed ownership verification question."""

    prompt: str = Field(min_length=5, max_length=240)
    expected_answer: str = Field(min_length=1, max_length=160)


class VerificationQuestionPublic(BaseModel):
    """Public verification question without expected answer or hash."""

    question_id: str
    prompt: str


class VerificationQuestionStored(BaseModel):
    """Server-side persisted verification question with salted scrypt hash."""

    question_id: str
    prompt: str
    answer_hash: str


class ReportCreateRequest(BaseModel):
    """Payload for creating a lost or found item report."""

    report_type: ReportType
    title: str = Field(min_length=3, max_length=140)
    category: str = Field(min_length=2, max_length=64)
    description: str = Field(min_length=10, max_length=2000)
    brand: str | None = Field(default=None, max_length=80)
    model_name: str | None = Field(default=None, max_length=80)
    primary_color: str | None = Field(default=None, max_length=40)
    secondary_colors: list[str] = Field(default_factory=list, max_length=6)
    material: str | None = Field(default=None, max_length=60)
    shape: str | None = Field(default=None, max_length=60)
    distinctive_features: list[str] = Field(default_factory=list, max_length=12)
    visible_markings: list[str] = Field(default_factory=list, max_length=12)
    condition: str | None = Field(default=None, max_length=60)
    location_text: str = Field(min_length=2, max_length=180)
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    event_time: datetime
    media_ids: list[str] = Field(default_factory=list, max_length=3)
    # Confidential ownership / contact fields (protected from public exposure)
    confidential_details: str | None = Field(default=None, max_length=1000)
    private_contact: str | None = Field(default=None, max_length=240)
    verification_questions: list[VerificationQuestionInput] = Field(default_factory=list, max_length=3)
    auto_investigate: bool = True

    @field_validator("secondary_colors", "distinctive_features", "visible_markings")
    @classmethod
    def clean_list_items(cls, values: list[str]) -> list[str]:
        return [v.strip()[:120] for v in values if v and v.strip()]


class PublicReportResponse(BaseModel):
    """Sanitized report projection safe for cross-session matching and display."""

    id: str
    report_type: ReportType
    status: ReportStatus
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
    event_time: datetime
    media_urls: list[str] = Field(default_factory=list)
    extracted_evidence: ExtractedEvidence | None = None
    analysis_mode: AnalysisMode = "deterministic_fallback"
    verification_questions: list[VerificationQuestionPublic] = Field(default_factory=list)
    latest_investigation_id: str | None = None
    is_owner: bool = False
    is_demo: bool = False
    created_at: datetime
    updated_at: datetime


class OwnerReportResponse(PublicReportResponse):
    """Extended owner-only report projection including owner confidential fields."""

    confidential_details: str | None = None
    private_contact: str | None = None
    latitude: float | None = None
    longitude: float | None = None


class ReportCreatedEnvelope(BaseModel):
    """Response when creating a report, including automatic investigation results."""

    report: OwnerReportResponse
    investigation: "InvestigationResponse | None" = None


class ComponentScore(BaseModel):
    """Individual matching evidence component result."""

    name: str
    score: float | None = Field(default=None, ge=0.0, le=1.0)
    weight: float = Field(ge=0.0, le=1.0)
    available: bool
    summary: str


class ContradictionItem(BaseModel):
    """Detected factual contradiction between two reports."""

    contradiction_type: str
    severity: Literal["minor", "moderate", "strong"]
    penalty: float = Field(ge=0.0, le=1.0)
    description: str


class MatchResponse(BaseModel):
    """Explainable match record comparing a lost report and a found report."""

    id: str
    lost_report_id: str
    found_report_id: str
    investigation_id: str
    overall_score: float = Field(ge=0.0, le=1.0)
    evidence_coverage: float = Field(ge=0.0, le=1.0)
    semantic_score: float | None = Field(default=None, ge=0.0, le=1.0)
    visual_score: float | None = Field(default=None, ge=0.0, le=1.0)
    geographical_score: float | None = Field(default=None, ge=0.0, le=1.0)
    temporal_score: float | None = Field(default=None, ge=0.0, le=1.0)
    distinctive_score: float | None = Field(default=None, ge=0.0, le=1.0)
    distance_km: float | None = None
    components: list[ComponentScore]
    supporting_evidence: list[str]
    contradictory_evidence: list[ContradictionItem]
    missing_information: list[str]
    explanation: str
    explanation_mode: AnalysisMode = "deterministic_fallback"
    recommended_action: str
    score_disclaimer: str = (
        "Similarity indicator computed from available evidence; human ownership verification is required."
    )
    status: Literal["candidate", "claimed", "verified", "rejected", "recovered"] = "candidate"
    lost_report: PublicReportResponse | None = None
    found_report: PublicReportResponse | None = None
    created_at: datetime
    updated_at: datetime


class AgentStepTrace(BaseModel):
    """Persisted execution trace for one agent in the bounded investigation workflow."""

    agent_name: str
    role: str
    status: Literal["completed", "warning", "skipped", "failed"]
    started_at: datetime
    completed_at: datetime
    duration_ms: float = Field(ge=0.0)
    summary: str
    details: dict[str, Any] = Field(default_factory=dict)


class InvestigationCreateRequest(BaseModel):
    """Trigger a new or re-run investigation for a report."""

    report_id: str = Field(min_length=4, max_length=120)
    max_candidates: int = Field(default=25, ge=1, le=100)


class InvestigationResponse(BaseModel):
    """Full persisted investigation state and ranked matches."""

    id: str
    source_report_id: str
    source_report_type: ReportType
    status: InvestigationStatus
    analysis_mode: AnalysisMode
    total_candidates_scanned: int
    matches_found: int
    steps: list[AgentStepTrace]
    match_ids: list[str]
    matches: list[MatchResponse] = Field(default_factory=list)
    started_at: datetime
    completed_at: datetime | None = None
    duration_ms: float = 0.0
    error_message: str | None = None


class ClaimAnswerInput(BaseModel):
    """Claimant's response to one verification question."""

    question_id: str = Field(min_length=2, max_length=80)
    answer: str = Field(min_length=1, max_length=200)


class ClaimCreateRequest(BaseModel):
    """Submit an ownership claim for a candidate match."""

    match_id: str = Field(min_length=4, max_length=120)
    claimant_note: str = Field(default="", max_length=1000)
    answers: list[ClaimAnswerInput] = Field(default_factory=list, max_length=5)


class ClaimVerifyAttemptRequest(BaseModel):
    """Retry verification answers on an existing claim under review."""

    answers: list[ClaimAnswerInput] = Field(min_length=1, max_length=5)


class ClaimReviewRequest(BaseModel):
    """Authorized finder decision on an ownership claim."""

    decision: Literal["approve", "reject"]
    review_note: str = Field(default="", max_length=600)


class ClaimRecoverRequest(BaseModel):
    """Authorized recovery confirmation request."""

    handoff_note: str = Field(default="", max_length=600)


class ClaimQuestionEvaluation(BaseModel):
    """Result of evaluating a verification question without exposing the secret answer."""

    question_id: str
    prompt: str
    matched: bool


class ClaimResponse(BaseModel):
    """Sanitized claim state returned to claimant or authorized finder."""

    id: str
    match_id: str
    lost_report_id: str
    found_report_id: str
    status: ClaimStatus
    claimant_note: str
    attempts_used: int
    max_attempts: int
    automated_verification_passed: bool
    question_evaluations: list[ClaimQuestionEvaluation] = Field(default_factory=list)
    review_note: str | None = None
    handoff_note: str | None = None
    viewer_role: Literal["claimant", "finder", "owner_and_finder"]
    can_review: bool = False
    can_recover: bool = False
    created_at: datetime
    updated_at: datetime
    reviewed_at: datetime | None = None
    recovered_at: datetime | None = None


class NotificationResponse(BaseModel):
    """Genuine event-driven notification."""

    id: str
    title: str
    message: str
    kind: Literal["match_found", "claim_submitted", "claim_reviewed", "item_recovered", "security_alert"]
    related_id: str | None = None
    read: bool = False
    created_at: datetime


class DetectiveChatRequest(BaseModel):
    """Conversational turn with Reclaim Detective."""

    message: str = Field(min_length=1, max_length=1500)
    report_id: str | None = Field(default=None, max_length=120)
    match_id: str | None = Field(default=None, max_length=120)


class DetectiveChatResponse(BaseModel):
    """Grounded Reclaim Detective response."""

    reply: str
    mode: AnalysisMode
    provider_status: ProviderStatus = "deterministic_fallback"
    model_identifier: str
    referenced_report_ids: list[str] = Field(default_factory=list)
    referenced_match_ids: list[str] = Field(default_factory=list)
    suggested_followups: list[str] = Field(default_factory=list)
    safety_notice: str | None = None


class DashboardStats(BaseModel):
    """Real computed statistics from persisted session/accessible records."""

    my_lost_count: int
    my_found_count: int
    active_investigations_count: int
    potential_matches_count: int
    pending_claims_count: int
    recovered_items_count: int
    analysis_mode: AnalysisMode
    provider_status: ProviderStatus = "deterministic_fallback"
    gemini_configured: bool


class AuditEventResponse(BaseModel):
    """Timeline audit event for dashboard and case history."""

    id: str
    event_type: str
    summary: str
    entity_type: str
    entity_id: str
    created_at: datetime


class DashboardResponse(BaseModel):
    """Complete dashboard payload derived strictly from stored records."""

    stats: DashboardStats
    recent_reports: list[OwnerReportResponse]
    recent_investigations: list[InvestigationResponse]
    top_matches: list[MatchResponse]
    recent_claims: list[ClaimResponse]
    notifications: list[NotificationResponse]
    audit_events: list[AuditEventResponse]


class SessionInfoResponse(BaseModel):
    """Active session metadata and CSRF token."""

    session_id: str
    csrf_token: str
    expires_at: datetime
    demo_initialized: bool
    gemini_configured: bool
    provider_status: ProviderStatus = "deterministic_fallback"
    storage_backend: str


class DemoSeedResponse(BaseModel):
    """Result of initializing the isolated 6-scenario evaluator demo."""

    initialized: bool
    session_id: str
    reports_created: int
    investigations_executed: int
    matches_computed: int
    claims_seeded: int
    scenario_summary: list[dict[str, Any]]
    analysis_mode: AnalysisMode


class MediaUploadResponse(BaseModel):
    """Metadata returned after validating and sanitizing an uploaded image."""

    media_id: str
    media_url: str
    content_type: str
    width: int
    height: int
    sha256: str


class PaginatedResponse(BaseModel):
    """Generic pagination metadata."""

    total: int
    limit: int
    offset: int
    items: list[Any]
