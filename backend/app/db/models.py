"""SQLAlchemy 2.0 ORM models for PostgreSQL persistence."""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

JSONType = JSON().with_variant(JSONB(), "postgresql")


class Base(DeclarativeBase):
    """Declarative base for all Reclaim AI database tables."""


class SessionORM(Base):
    __tablename__ = "sessions"

    session_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    csrf_token: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    demo_initialized: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))


class MediaORM(Base):
    __tablename__ = "media"

    media_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner_session_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    demo_session_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    content_type: Mapped[str] = mapped_column(String(64), nullable=False)
    content_b64: Mapped[str] = mapped_column(Text, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    width: Mapped[int] = mapped_column(Integer, nullable=False)
    height: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ReportORM(Base):
    __tablename__ = "reports"
    __table_args__ = (
        CheckConstraint("report_type IN ('lost', 'found')", name="ck_reports_type"),
        CheckConstraint(
            "status IN ('open', 'investigating', 'matched', 'recovered', 'closed')",
            name="ck_reports_status",
        ),
        Index("ix_reports_created_at", "created_at"),
        Index("ix_reports_owner_created", "owner_session_id", "created_at"),
        Index("ix_reports_type_demo_created", "report_type", "demo_session_id", "created_at"),
        Index("ix_reports_status_created", "status", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner_session_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    demo_session_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    report_type: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="open")
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    brand: Mapped[str | None] = mapped_column(String(80), nullable=True)
    model_name: Mapped[str | None] = mapped_column(String(80), nullable=True)
    primary_color: Mapped[str | None] = mapped_column(String(40), nullable=True)
    secondary_colors: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    material: Mapped[str | None] = mapped_column(String(60), nullable=True)
    shape: Mapped[str | None] = mapped_column(String(60), nullable=True)
    distinctive_features: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    visible_markings: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    condition: Mapped[str | None] = mapped_column(String(60), nullable=True)
    location_text: Mapped[str] = mapped_column(String(200), nullable=False)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    event_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    media_ids: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    extracted_evidence: Mapped[dict[str, Any] | None] = mapped_column(JSONType, nullable=True)
    analysis_mode: Mapped[str] = mapped_column(String(32), nullable=False)
    embedding_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    latest_investigation_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    confidential_details: Mapped[str | None] = mapped_column(Text, nullable=True)
    private_contact: Mapped[str | None] = mapped_column(String(255), nullable=True)
    verification_questions: Mapped[list[dict[str, Any]]] = mapped_column(JSONType, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class EvidenceCacheORM(Base):
    __tablename__ = "evidence_cache"

    cache_key: Mapped[str] = mapped_column(String(128), primary_key=True)
    model_identifier: Mapped[str] = mapped_column(String(128), nullable=False)
    analysis_mode: Mapped[str] = mapped_column(String(32), nullable=False)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False)
    suggested_title: Mapped[str | None] = mapped_column(String(200), nullable=True)
    suggested_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class EmbeddingORM(Base):
    __tablename__ = "embeddings"

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    report_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    cache_key: Mapped[str] = mapped_column(String(128), nullable=False, unique=True, index=True)
    model_identifier: Mapped[str] = mapped_column(String(128), nullable=False)
    embedding_mode: Mapped[str] = mapped_column(String(32), nullable=False)
    dimensions: Mapped[int] = mapped_column(Integer, nullable=False)
    vector: Mapped[list[float]] = mapped_column(JSONType, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class InvestigationORM(Base):
    __tablename__ = "investigations"
    __table_args__ = (Index("ix_investigations_owner_started", "owner_session_id", "started_at"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner_session_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    demo_session_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    source_report_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    source_report_type: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    analysis_mode: Mapped[str] = mapped_column(String(32), nullable=False)
    total_candidates_scanned: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    matches_found: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    steps: Mapped[list[dict[str, Any]]] = mapped_column(JSONType, nullable=False, default=list)
    match_ids: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)


class MatchORM(Base):
    __tablename__ = "matches"
    __table_args__ = (
        UniqueConstraint("lost_report_id", "found_report_id", name="uq_matches_lost_found_pair"),
        CheckConstraint(
            "status IN ('candidate', 'claimed', 'verified', 'rejected', 'recovered')",
            name="ck_matches_status",
        ),
        Index("ix_matches_score_updated", "overall_score", "updated_at"),
    )

    id: Mapped[str] = mapped_column(String(140), primary_key=True)
    demo_session_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    investigation_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    lost_report_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    found_report_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    lost_owner_session_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    found_owner_session_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    overall_score: Mapped[float] = mapped_column(Float, nullable=False)
    evidence_coverage: Mapped[float] = mapped_column(Float, nullable=False)
    semantic_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    visual_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    geographical_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    temporal_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    distinctive_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    distance_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    components: Mapped[list[dict[str, Any]]] = mapped_column(JSONType, nullable=False, default=list)
    supporting_evidence: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    contradictory_evidence: Mapped[list[dict[str, Any]]] = mapped_column(JSONType, nullable=False, default=list)
    missing_information: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    explanation_mode: Mapped[str] = mapped_column(String(32), nullable=False)
    recommended_action: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="candidate")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ClaimORM(Base):
    __tablename__ = "claims"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'under_review', 'approved', 'rejected', 'recovered')",
            name="ck_claims_status",
        ),
        Index("ix_claims_updated_at", "updated_at"),
        Index(
            "uq_claims_active_per_claimant_found",
            "claimant_session_id",
            "found_report_id",
            unique=True,
            postgresql_where=text("status IN ('pending', 'under_review', 'approved')"),
        ),
        Index(
            "uq_claims_single_approved_or_recovered_per_found",
            "found_report_id",
            unique=True,
            postgresql_where=text("status IN ('approved', 'recovered')"),
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    demo_session_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    match_id: Mapped[str] = mapped_column(String(140), nullable=False, index=True)
    lost_report_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    found_report_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    claimant_session_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    finder_session_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    claimant_note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    attempts_used: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    automated_verification_passed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    question_evaluations: Mapped[list[dict[str, Any]]] = mapped_column(JSONType, nullable=False, default=list)
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    handoff_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    recovered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class NotificationORM(Base):
    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notifications_session_created", "session_id", "created_at"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    session_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    related_id: Mapped[str | None] = mapped_column(String(140), nullable=True)
    read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class AuditEventORM(Base):
    __tablename__ = "audit_events"
    __table_args__ = (Index("ix_audit_events_session_created", "session_id", "created_at"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    session_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(140), nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column("metadata", JSONType, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class RateLimitORM(Base):
    __tablename__ = "rate_limits"

    key: Mapped[str] = mapped_column(String(255), primary_key=True)
    count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    reset_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
