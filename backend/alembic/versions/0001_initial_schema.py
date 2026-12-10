"""Initial PostgreSQL schema for Reclaim AI.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-10 08:10:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial_schema"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSONType = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    op.create_table(
        "sessions",
        sa.Column("session_id", sa.String(length=128), nullable=False),
        sa.Column("csrf_token", sa.String(length=128), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("demo_initialized", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.PrimaryKeyConstraint("session_id"),
    )
    op.create_index("ix_sessions_expires_at", "sessions", ["expires_at"], unique=False)

    op.create_table(
        "media",
        sa.Column("media_id", sa.String(length=64), nullable=False),
        sa.Column("owner_session_id", sa.String(length=128), nullable=False),
        sa.Column("demo_session_id", sa.String(length=128), nullable=True),
        sa.Column("content_type", sa.String(length=64), nullable=False),
        sa.Column("content_b64", sa.Text(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("media_id"),
    )
    op.create_index("ix_media_demo_session_id", "media", ["demo_session_id"], unique=False)
    op.create_index("ix_media_owner_session_id", "media", ["owner_session_id"], unique=False)
    op.create_index("ix_media_sha256", "media", ["sha256"], unique=False)

    op.create_table(
        "reports",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("owner_session_id", sa.String(length=128), nullable=False),
        sa.Column("demo_session_id", sa.String(length=128), nullable=True),
        sa.Column("report_type", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("brand", sa.String(length=80), nullable=True),
        sa.Column("model_name", sa.String(length=80), nullable=True),
        sa.Column("primary_color", sa.String(length=40), nullable=True),
        sa.Column("secondary_colors", JSONType, nullable=False),
        sa.Column("material", sa.String(length=60), nullable=True),
        sa.Column("shape", sa.String(length=60), nullable=True),
        sa.Column("distinctive_features", JSONType, nullable=False),
        sa.Column("visible_markings", JSONType, nullable=False),
        sa.Column("condition", sa.String(length=60), nullable=True),
        sa.Column("location_text", sa.String(length=200), nullable=False),
        sa.Column("latitude", sa.Float(), nullable=True),
        sa.Column("longitude", sa.Float(), nullable=True),
        sa.Column("event_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("media_ids", JSONType, nullable=False),
        sa.Column("extracted_evidence", JSONType, nullable=True),
        sa.Column("analysis_mode", sa.String(length=32), nullable=False),
        sa.Column("embedding_id", sa.String(length=128), nullable=True),
        sa.Column("latest_investigation_id", sa.String(length=64), nullable=True),
        sa.Column("confidential_details", sa.Text(), nullable=True),
        sa.Column("private_contact", sa.String(length=255), nullable=True),
        sa.Column("verification_questions", JSONType, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("report_type IN ('lost', 'found')", name="ck_reports_type"),
        sa.CheckConstraint(
            "status IN ('open', 'investigating', 'matched', 'recovered', 'closed')",
            name="ck_reports_status",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_reports_category", "reports", ["category"], unique=False)
    op.create_index("ix_reports_created_at", "reports", ["created_at"], unique=False)
    op.create_index("ix_reports_demo_session_id", "reports", ["demo_session_id"], unique=False)
    op.create_index("ix_reports_owner_created", "reports", ["owner_session_id", "created_at"], unique=False)
    op.create_index("ix_reports_owner_session_id", "reports", ["owner_session_id"], unique=False)
    op.create_index("ix_reports_status_created", "reports", ["status", "created_at"], unique=False)
    op.create_index(
        "ix_reports_type_demo_created",
        "reports",
        ["report_type", "demo_session_id", "created_at"],
        unique=False,
    )

    op.create_table(
        "evidence_cache",
        sa.Column("cache_key", sa.String(length=128), nullable=False),
        sa.Column("model_identifier", sa.String(length=128), nullable=False),
        sa.Column("analysis_mode", sa.String(length=32), nullable=False),
        sa.Column("evidence", JSONType, nullable=False),
        sa.Column("suggested_title", sa.String(length=200), nullable=True),
        sa.Column("suggested_description", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("cache_key"),
    )

    op.create_table(
        "embeddings",
        sa.Column("id", sa.String(length=128), nullable=False),
        sa.Column("report_id", sa.String(length=64), nullable=True),
        sa.Column("cache_key", sa.String(length=128), nullable=False),
        sa.Column("model_identifier", sa.String(length=128), nullable=False),
        sa.Column("embedding_mode", sa.String(length=32), nullable=False),
        sa.Column("dimensions", sa.Integer(), nullable=False),
        sa.Column("vector", JSONType, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_embeddings_cache_key", "embeddings", ["cache_key"], unique=True)
    op.create_index("ix_embeddings_report_id", "embeddings", ["report_id"], unique=False)

    op.create_table(
        "investigations",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("owner_session_id", sa.String(length=128), nullable=False),
        sa.Column("demo_session_id", sa.String(length=128), nullable=True),
        sa.Column("source_report_id", sa.String(length=64), nullable=False),
        sa.Column("source_report_type", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("analysis_mode", sa.String(length=32), nullable=False),
        sa.Column("total_candidates_scanned", sa.Integer(), nullable=False),
        sa.Column("matches_found", sa.Integer(), nullable=False),
        sa.Column("steps", JSONType, nullable=False),
        sa.Column("match_ids", JSONType, nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("duration_ms", sa.Float(), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_investigations_demo_session_id", "investigations", ["demo_session_id"], unique=False)
    op.create_index(
        "ix_investigations_owner_started", "investigations", ["owner_session_id", "started_at"], unique=False
    )
    op.create_index("ix_investigations_owner_session_id", "investigations", ["owner_session_id"], unique=False)
    op.create_index("ix_investigations_source_report_id", "investigations", ["source_report_id"], unique=False)

    op.create_table(
        "matches",
        sa.Column("id", sa.String(length=140), nullable=False),
        sa.Column("demo_session_id", sa.String(length=128), nullable=True),
        sa.Column("investigation_id", sa.String(length=64), nullable=False),
        sa.Column("lost_report_id", sa.String(length=64), nullable=False),
        sa.Column("found_report_id", sa.String(length=64), nullable=False),
        sa.Column("lost_owner_session_id", sa.String(length=128), nullable=False),
        sa.Column("found_owner_session_id", sa.String(length=128), nullable=False),
        sa.Column("overall_score", sa.Float(), nullable=False),
        sa.Column("evidence_coverage", sa.Float(), nullable=False),
        sa.Column("semantic_score", sa.Float(), nullable=True),
        sa.Column("visual_score", sa.Float(), nullable=True),
        sa.Column("geographical_score", sa.Float(), nullable=True),
        sa.Column("temporal_score", sa.Float(), nullable=True),
        sa.Column("distinctive_score", sa.Float(), nullable=True),
        sa.Column("distance_km", sa.Float(), nullable=True),
        sa.Column("components", JSONType, nullable=False),
        sa.Column("supporting_evidence", JSONType, nullable=False),
        sa.Column("contradictory_evidence", JSONType, nullable=False),
        sa.Column("missing_information", JSONType, nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("explanation_mode", sa.String(length=32), nullable=False),
        sa.Column("recommended_action", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('candidate', 'claimed', 'verified', 'rejected', 'recovered')",
            name="ck_matches_status",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("lost_report_id", "found_report_id", name="uq_matches_lost_found_pair"),
    )
    op.create_index("ix_matches_demo_session_id", "matches", ["demo_session_id"], unique=False)
    op.create_index("ix_matches_found_owner_session_id", "matches", ["found_owner_session_id"], unique=False)
    op.create_index("ix_matches_found_report_id", "matches", ["found_report_id"], unique=False)
    op.create_index("ix_matches_investigation_id", "matches", ["investigation_id"], unique=False)
    op.create_index("ix_matches_lost_owner_session_id", "matches", ["lost_owner_session_id"], unique=False)
    op.create_index("ix_matches_lost_report_id", "matches", ["lost_report_id"], unique=False)
    op.create_index("ix_matches_score_updated", "matches", ["overall_score", "updated_at"], unique=False)

    op.create_table(
        "claims",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("demo_session_id", sa.String(length=128), nullable=True),
        sa.Column("match_id", sa.String(length=140), nullable=False),
        sa.Column("lost_report_id", sa.String(length=64), nullable=False),
        sa.Column("found_report_id", sa.String(length=64), nullable=False),
        sa.Column("claimant_session_id", sa.String(length=128), nullable=False),
        sa.Column("finder_session_id", sa.String(length=128), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("claimant_note", sa.Text(), nullable=False),
        sa.Column("attempts_used", sa.Integer(), nullable=False),
        sa.Column("max_attempts", sa.Integer(), nullable=False),
        sa.Column("automated_verification_passed", sa.Boolean(), nullable=False),
        sa.Column("question_evaluations", JSONType, nullable=False),
        sa.Column("review_note", sa.Text(), nullable=True),
        sa.Column("handoff_note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("recovered_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('pending', 'under_review', 'approved', 'rejected', 'recovered')",
            name="ck_claims_status",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_claims_claimant_session_id", "claims", ["claimant_session_id"], unique=False)
    op.create_index("ix_claims_demo_session_id", "claims", ["demo_session_id"], unique=False)
    op.create_index("ix_claims_finder_session_id", "claims", ["finder_session_id"], unique=False)
    op.create_index("ix_claims_found_report_id", "claims", ["found_report_id"], unique=False)
    op.create_index("ix_claims_lost_report_id", "claims", ["lost_report_id"], unique=False)
    op.create_index("ix_claims_match_id", "claims", ["match_id"], unique=False)
    op.create_index("ix_claims_updated_at", "claims", ["updated_at"], unique=False)
    op.create_index(
        "uq_claims_active_per_claimant_found",
        "claims",
        ["claimant_session_id", "found_report_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('pending', 'under_review', 'approved')"),
    )
    op.create_index(
        "uq_claims_single_approved_or_recovered_per_found",
        "claims",
        ["found_report_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('approved', 'recovered')"),
    )

    op.create_table(
        "notifications",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("session_id", sa.String(length=128), nullable=False),
        sa.Column("title", sa.String(length=240), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("related_id", sa.String(length=140), nullable=True),
        sa.Column("read", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_notifications_session_created", "notifications", ["session_id", "created_at"], unique=False)
    op.create_index("ix_notifications_session_id", "notifications", ["session_id"], unique=False)

    op.create_table(
        "audit_events",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("session_id", sa.String(length=128), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("entity_type", sa.String(length=64), nullable=False),
        sa.Column("entity_id", sa.String(length=140), nullable=False),
        sa.Column("metadata", JSONType, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_audit_events_session_created", "audit_events", ["session_id", "created_at"], unique=False)
    op.create_index("ix_audit_events_session_id", "audit_events", ["session_id"], unique=False)

    op.create_table(
        "rate_limits",
        sa.Column("key", sa.String(length=255), nullable=False),
        sa.Column("count", sa.Integer(), nullable=False),
        sa.Column("reset_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("key"),
    )
    op.create_index("ix_rate_limits_reset_at", "rate_limits", ["reset_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_rate_limits_reset_at", table_name="rate_limits")
    op.drop_table("rate_limits")

    op.drop_index("ix_audit_events_session_id", table_name="audit_events")
    op.drop_index("ix_audit_events_session_created", table_name="audit_events")
    op.drop_table("audit_events")

    op.drop_index("ix_notifications_session_id", table_name="notifications")
    op.drop_index("ix_notifications_session_created", table_name="notifications")
    op.drop_table("notifications")

    op.drop_index("uq_claims_single_approved_or_recovered_per_found", table_name="claims")
    op.drop_index("uq_claims_active_per_claimant_found", table_name="claims")
    op.drop_index("ix_claims_updated_at", table_name="claims")
    op.drop_index("ix_claims_match_id", table_name="claims")
    op.drop_index("ix_claims_lost_report_id", table_name="claims")
    op.drop_index("ix_claims_found_report_id", table_name="claims")
    op.drop_index("ix_claims_finder_session_id", table_name="claims")
    op.drop_index("ix_claims_demo_session_id", table_name="claims")
    op.drop_index("ix_claims_claimant_session_id", table_name="claims")
    op.drop_table("claims")

    op.drop_index("ix_matches_score_updated", table_name="matches")
    op.drop_index("ix_matches_lost_report_id", table_name="matches")
    op.drop_index("ix_matches_lost_owner_session_id", table_name="matches")
    op.drop_index("ix_matches_investigation_id", table_name="matches")
    op.drop_index("ix_matches_found_report_id", table_name="matches")
    op.drop_index("ix_matches_found_owner_session_id", table_name="matches")
    op.drop_index("ix_matches_demo_session_id", table_name="matches")
    op.drop_table("matches")

    op.drop_index("ix_investigations_source_report_id", table_name="investigations")
    op.drop_index("ix_investigations_owner_session_id", table_name="investigations")
    op.drop_index("ix_investigations_owner_started", table_name="investigations")
    op.drop_index("ix_investigations_demo_session_id", table_name="investigations")
    op.drop_table("investigations")

    op.drop_index("ix_embeddings_report_id", table_name="embeddings")
    op.drop_index("ix_embeddings_cache_key", table_name="embeddings")
    op.drop_table("embeddings")

    op.drop_table("evidence_cache")

    op.drop_index("ix_reports_type_demo_created", table_name="reports")
    op.drop_index("ix_reports_status_created", table_name="reports")
    op.drop_index("ix_reports_owner_session_id", table_name="reports")
    op.drop_index("ix_reports_owner_created", table_name="reports")
    op.drop_index("ix_reports_demo_session_id", table_name="reports")
    op.drop_index("ix_reports_created_at", table_name="reports")
    op.drop_index("ix_reports_category", table_name="reports")
    op.drop_table("reports")

    op.drop_index("ix_media_sha256", table_name="media")
    op.drop_index("ix_media_owner_session_id", table_name="media")
    op.drop_index("ix_media_demo_session_id", table_name="media")
    op.drop_table("media")

    op.drop_index("ix_sessions_expires_at", table_name="sessions")
    op.drop_table("sessions")
