"""PostgreSQL SQLAlchemy 2.0 repository implementations for Render production persistence."""

from datetime import UTC, datetime

from sqlalchemy import case, delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.core.exceptions import ConflictError
from app.db.models import (
    AuditEventORM,
    ClaimORM,
    EmbeddingORM,
    EvidenceCacheORM,
    InvestigationORM,
    MatchORM,
    MediaORM,
    NotificationORM,
    RateLimitORM,
    ReportORM,
    SessionORM,
)
from app.models.domain import (
    AuditEventRecord,
    ClaimRecord,
    EmbeddingRecord,
    EvidenceCacheRecord,
    InvestigationRecord,
    MatchRecord,
    MediaRecord,
    NotificationRecord,
    ReportRecord,
    SessionRecord,
)
from app.repositories.base import (
    AuditEventRepository,
    ClaimRepository,
    EmbeddingRepository,
    EvidenceCacheRepository,
    InvestigationRepository,
    MatchRepository,
    MediaRepository,
    NotificationRepository,
    RateLimitRepository,
    ReportRepository,
    RepositoryRegistry,
    SessionRepository,
)
from app.schemas.api import (
    AgentStepTrace,
    ClaimQuestionEvaluation,
    ComponentScore,
    ContradictionItem,
    ExtractedEvidence,
    ReportStatus,
    ReportType,
    VerificationQuestionStored,
)


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _as_utc_opt(dt: datetime | None) -> datetime | None:
    return _as_utc(dt) if dt is not None else None


def _to_session(row: SessionORM) -> SessionRecord:
    return SessionRecord(
        session_id=row.session_id,
        csrf_token=row.csrf_token,
        created_at=_as_utc(row.created_at),
        expires_at=_as_utc(row.expires_at),
        demo_initialized=row.demo_initialized,
    )


def _to_media(row: MediaORM) -> MediaRecord:
    return MediaRecord(
        media_id=row.media_id,
        owner_session_id=row.owner_session_id,
        demo_session_id=row.demo_session_id,
        content_type=row.content_type,
        content_b64=row.content_b64,
        sha256=row.sha256,
        width=row.width,
        height=row.height,
        created_at=_as_utc(row.created_at),
    )


def _to_report(row: ReportORM) -> ReportRecord:
    return ReportRecord(
        id=row.id,
        owner_session_id=row.owner_session_id,
        demo_session_id=row.demo_session_id,
        report_type=row.report_type,  # type: ignore[arg-type]
        status=row.status,  # type: ignore[arg-type]
        title=row.title,
        category=row.category,
        description=row.description,
        brand=row.brand,
        model_name=row.model_name,
        primary_color=row.primary_color,
        secondary_colors=list(row.secondary_colors or []),
        material=row.material,
        shape=row.shape,
        distinctive_features=list(row.distinctive_features or []),
        visible_markings=list(row.visible_markings or []),
        condition=row.condition,
        location_text=row.location_text,
        latitude=row.latitude,
        longitude=row.longitude,
        event_time=_as_utc(row.event_time),
        media_ids=list(row.media_ids or []),
        extracted_evidence=(
            ExtractedEvidence.model_validate(row.extracted_evidence) if row.extracted_evidence else None
        ),
        analysis_mode=row.analysis_mode,  # type: ignore[arg-type]
        embedding_id=row.embedding_id,
        latest_investigation_id=row.latest_investigation_id,
        confidential_details=row.confidential_details,
        private_contact=row.private_contact,
        verification_questions=[
            VerificationQuestionStored.model_validate(q) for q in (row.verification_questions or [])
        ],
        created_at=_as_utc(row.created_at),
        updated_at=_as_utc(row.updated_at),
    )


def _to_investigation(row: InvestigationORM) -> InvestigationRecord:
    return InvestigationRecord(
        id=row.id,
        owner_session_id=row.owner_session_id,
        demo_session_id=row.demo_session_id,
        source_report_id=row.source_report_id,
        source_report_type=row.source_report_type,  # type: ignore[arg-type]
        status=row.status,  # type: ignore[arg-type]
        analysis_mode=row.analysis_mode,  # type: ignore[arg-type]
        total_candidates_scanned=row.total_candidates_scanned,
        matches_found=row.matches_found,
        steps=[AgentStepTrace.model_validate(s) for s in (row.steps or [])],
        match_ids=list(row.match_ids or []),
        started_at=_as_utc(row.started_at),
        completed_at=_as_utc_opt(row.completed_at),
        duration_ms=row.duration_ms,
        error_message=row.error_message,
    )


def _to_match(row: MatchORM) -> MatchRecord:
    return MatchRecord(
        id=row.id,
        demo_session_id=row.demo_session_id,
        investigation_id=row.investigation_id,
        lost_report_id=row.lost_report_id,
        found_report_id=row.found_report_id,
        lost_owner_session_id=row.lost_owner_session_id,
        found_owner_session_id=row.found_owner_session_id,
        overall_score=row.overall_score,
        evidence_coverage=row.evidence_coverage,
        semantic_score=row.semantic_score,
        visual_score=row.visual_score,
        geographical_score=row.geographical_score,
        temporal_score=row.temporal_score,
        distinctive_score=row.distinctive_score,
        distance_km=row.distance_km,
        components=[ComponentScore.model_validate(c) for c in (row.components or [])],
        supporting_evidence=list(row.supporting_evidence or []),
        contradictory_evidence=[ContradictionItem.model_validate(c) for c in (row.contradictory_evidence or [])],
        missing_information=list(row.missing_information or []),
        explanation=row.explanation,
        explanation_mode=row.explanation_mode,  # type: ignore[arg-type]
        recommended_action=row.recommended_action,
        status=row.status,  # type: ignore[arg-type]
        created_at=_as_utc(row.created_at),
        updated_at=_as_utc(row.updated_at),
    )


def _to_claim(row: ClaimORM) -> ClaimRecord:
    return ClaimRecord(
        id=row.id,
        demo_session_id=row.demo_session_id,
        match_id=row.match_id,
        lost_report_id=row.lost_report_id,
        found_report_id=row.found_report_id,
        claimant_session_id=row.claimant_session_id,
        finder_session_id=row.finder_session_id,
        status=row.status,  # type: ignore[arg-type]
        claimant_note=row.claimant_note,
        attempts_used=row.attempts_used,
        max_attempts=row.max_attempts,
        automated_verification_passed=row.automated_verification_passed,
        question_evaluations=[ClaimQuestionEvaluation.model_validate(q) for q in (row.question_evaluations or [])],
        review_note=row.review_note,
        handoff_note=row.handoff_note,
        created_at=_as_utc(row.created_at),
        updated_at=_as_utc(row.updated_at),
        reviewed_at=_as_utc_opt(row.reviewed_at),
        recovered_at=_as_utc_opt(row.recovered_at),
    )


def _to_notification(row: NotificationORM) -> NotificationRecord:
    return NotificationRecord(
        id=row.id,
        session_id=row.session_id,
        title=row.title,
        message=row.message,
        kind=row.kind,  # type: ignore[arg-type]
        related_id=row.related_id,
        read=row.read,
        created_at=_as_utc(row.created_at),
    )


def _to_audit_event(row: AuditEventORM) -> AuditEventRecord:
    return AuditEventRecord(
        id=row.id,
        session_id=row.session_id,
        event_type=row.event_type,
        summary=row.summary,
        entity_type=row.entity_type,
        entity_id=row.entity_id,
        metadata=dict(row.metadata_json or {}),
        created_at=_as_utc(row.created_at),
    )


class PostgresSessionRepository(SessionRepository):
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._sf = session_factory

    async def create(self, session: SessionRecord) -> SessionRecord:
        async with self._sf() as db, db.begin():
            db.add(
                SessionORM(
                    session_id=session.session_id,
                    csrf_token=session.csrf_token,
                    created_at=session.created_at,
                    expires_at=session.expires_at,
                    demo_initialized=session.demo_initialized,
                )
            )
        return session

    async def get(self, session_id: str) -> SessionRecord | None:
        async with self._sf() as db:
            row = await db.get(SessionORM, session_id)
            return _to_session(row) if row is not None else None

    async def update(self, session: SessionRecord) -> SessionRecord:
        async with self._sf() as db, db.begin():
            await db.merge(
                SessionORM(
                    session_id=session.session_id,
                    csrf_token=session.csrf_token,
                    created_at=session.created_at,
                    expires_at=session.expires_at,
                    demo_initialized=session.demo_initialized,
                )
            )
        return session

    async def delete(self, session_id: str) -> None:
        async with self._sf() as db, db.begin():
            await db.execute(delete(SessionORM).where(SessionORM.session_id == session_id))


class PostgresMediaRepository(MediaRepository):
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._sf = session_factory

    async def create(self, media: MediaRecord) -> MediaRecord:
        async with self._sf() as db, db.begin():
            db.add(
                MediaORM(
                    media_id=media.media_id,
                    owner_session_id=media.owner_session_id,
                    demo_session_id=media.demo_session_id,
                    content_type=media.content_type,
                    content_b64=media.content_b64,
                    sha256=media.sha256,
                    width=media.width,
                    height=media.height,
                    created_at=media.created_at,
                )
            )
        return media

    async def get(self, media_id: str) -> MediaRecord | None:
        async with self._sf() as db:
            row = await db.get(MediaORM, media_id)
            return _to_media(row) if row is not None else None

    async def delete_by_session(self, session_id: str) -> int:
        async with self._sf() as db, db.begin():
            result = await db.execute(delete(MediaORM).where(MediaORM.owner_session_id == session_id))
            return int(result.rowcount or 0)


class PostgresReportRepository(ReportRepository):
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._sf = session_factory

    @staticmethod
    def _to_orm(report: ReportRecord) -> ReportORM:
        return ReportORM(
            id=report.id,
            owner_session_id=report.owner_session_id,
            demo_session_id=report.demo_session_id,
            report_type=report.report_type,
            status=report.status,
            title=report.title,
            category=report.category,
            description=report.description,
            brand=report.brand,
            model_name=report.model_name,
            primary_color=report.primary_color,
            secondary_colors=list(report.secondary_colors),
            material=report.material,
            shape=report.shape,
            distinctive_features=list(report.distinctive_features),
            visible_markings=list(report.visible_markings),
            condition=report.condition,
            location_text=report.location_text,
            latitude=report.latitude,
            longitude=report.longitude,
            event_time=report.event_time,
            media_ids=list(report.media_ids),
            extracted_evidence=(
                report.extracted_evidence.model_dump(mode="json") if report.extracted_evidence else None
            ),
            analysis_mode=report.analysis_mode,
            embedding_id=report.embedding_id,
            latest_investigation_id=report.latest_investigation_id,
            confidential_details=report.confidential_details,
            private_contact=report.private_contact,
            verification_questions=[q.model_dump(mode="json") for q in report.verification_questions],
            created_at=report.created_at,
            updated_at=report.updated_at,
        )

    async def create(self, report: ReportRecord) -> ReportRecord:
        async with self._sf() as db, db.begin():
            db.add(self._to_orm(report))
        return report

    async def get(self, report_id: str) -> ReportRecord | None:
        async with self._sf() as db:
            row = await db.get(ReportORM, report_id)
            return _to_report(row) if row is not None else None

    async def update(self, report: ReportRecord) -> ReportRecord:
        async with self._sf() as db, db.begin():
            await db.merge(self._to_orm(report))
        return report

    async def delete(self, report_id: str) -> bool:
        async with self._sf() as db, db.begin():
            result = await db.execute(delete(ReportORM).where(ReportORM.id == report_id))
            return bool((result.rowcount or 0) > 0)

    async def list_reports(
        self,
        *,
        viewer_session_id: str,
        report_type: ReportType | None = None,
        category: str | None = None,
        status: ReportStatus | None = None,
        mine_only: bool = False,
        include_demo: bool = True,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[ReportRecord], int]:
        conditions = []
        if include_demo:
            conditions.append(or_(ReportORM.demo_session_id.is_(None), ReportORM.demo_session_id == viewer_session_id))
        else:
            conditions.append(ReportORM.demo_session_id.is_(None))

        if mine_only:
            conditions.append(ReportORM.owner_session_id == viewer_session_id)
        if report_type:
            conditions.append(ReportORM.report_type == report_type)
        if category:
            conditions.append(func.lower(ReportORM.category) == category.lower())
        if status:
            conditions.append(ReportORM.status == status)

        async with self._sf() as db:
            total_stmt = select(func.count()).select_from(ReportORM).where(*conditions)
            total = int((await db.execute(total_stmt)).scalar_one())

            rows_stmt = (
                select(ReportORM)
                .where(*conditions)
                .order_by(ReportORM.created_at.desc())
                .limit(limit)
                .offset(offset)
            )
            rows = (await db.execute(rows_stmt)).scalars().all()
            return [_to_report(r) for r in rows], total

    async def list_candidates(
        self,
        *,
        target_type: ReportType,
        demo_session_id: str | None,
        category: str | None = None,
        limit: int = 40,
    ) -> list[ReportRecord]:
        conditions = [
            ReportORM.report_type == target_type,
            ReportORM.status.notin_(("recovered", "closed")),
        ]
        if demo_session_id is not None:
            conditions.append(ReportORM.demo_session_id == demo_session_id)
        else:
            conditions.append(ReportORM.demo_session_id.is_(None))

        order_clauses = []
        if category:
            order_clauses.append((func.lower(ReportORM.category) == category.lower()).desc())
        order_clauses.append(ReportORM.created_at.desc())

        async with self._sf() as db:
            stmt = select(ReportORM).where(*conditions).order_by(*order_clauses).limit(limit)
            rows = (await db.execute(stmt)).scalars().all()
            return [_to_report(r) for r in rows]

    async def delete_by_session(self, session_id: str, *, demo_only: bool = False) -> list[str]:
        predicate = (
            ReportORM.demo_session_id == session_id
            if demo_only
            else or_(ReportORM.owner_session_id == session_id, ReportORM.demo_session_id == session_id)
        )
        async with self._sf() as db, db.begin():
            result = await db.execute(delete(ReportORM).where(predicate).returning(ReportORM.id))
            return list(result.scalars().all())


class PostgresEvidenceCacheRepository(EvidenceCacheRepository):
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._sf = session_factory

    async def get(self, cache_key: str) -> EvidenceCacheRecord | None:
        async with self._sf() as db:
            row = await db.get(EvidenceCacheORM, cache_key)
            if row is None:
                return None
            return EvidenceCacheRecord(
                cache_key=row.cache_key,
                model_identifier=row.model_identifier,
                analysis_mode=row.analysis_mode,  # type: ignore[arg-type]
                evidence=ExtractedEvidence.model_validate(row.evidence),
                suggested_title=row.suggested_title,
                suggested_description=row.suggested_description,
                created_at=_as_utc(row.created_at),
            )

    async def set(self, record: EvidenceCacheRecord) -> EvidenceCacheRecord:
        stmt = (
            pg_insert(EvidenceCacheORM)
            .values(
                cache_key=record.cache_key,
                model_identifier=record.model_identifier,
                analysis_mode=record.analysis_mode,
                evidence=record.evidence.model_dump(mode="json"),
                suggested_title=record.suggested_title,
                suggested_description=record.suggested_description,
                created_at=record.created_at,
            )
            .on_conflict_do_update(
                index_elements=["cache_key"],
                set_={
                    "model_identifier": record.model_identifier,
                    "analysis_mode": record.analysis_mode,
                    "evidence": record.evidence.model_dump(mode="json"),
                    "suggested_title": record.suggested_title,
                    "suggested_description": record.suggested_description,
                    "created_at": record.created_at,
                },
            )
        )
        async with self._sf() as db, db.begin():
            await db.execute(stmt)
        return record


class PostgresEmbeddingRepository(EmbeddingRepository):
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._sf = session_factory

    @staticmethod
    def _to_domain(row: EmbeddingORM) -> EmbeddingRecord:
        return EmbeddingRecord(
            id=row.id,
            report_id=row.report_id,
            cache_key=row.cache_key,
            model_identifier=row.model_identifier,
            embedding_mode=row.embedding_mode,  # type: ignore[arg-type]
            dimensions=row.dimensions,
            vector=[float(v) for v in (row.vector or [])],
            created_at=_as_utc(row.created_at),
        )

    async def save(self, record: EmbeddingRecord) -> EmbeddingRecord:
        stmt = (
            pg_insert(EmbeddingORM)
            .values(
                id=record.id,
                report_id=record.report_id,
                cache_key=record.cache_key,
                model_identifier=record.model_identifier,
                embedding_mode=record.embedding_mode,
                dimensions=record.dimensions,
                vector=list(record.vector),
                created_at=record.created_at,
            )
            .on_conflict_do_update(
                index_elements=["cache_key"],
                set_={
                    "report_id": record.report_id,
                    "model_identifier": record.model_identifier,
                    "embedding_mode": record.embedding_mode,
                    "dimensions": record.dimensions,
                    "vector": list(record.vector),
                },
            )
            .returning(EmbeddingORM)
        )
        async with self._sf() as db, db.begin():
            row = (await db.execute(stmt)).scalar_one()
            return self._to_domain(row)

    async def get(self, embedding_id: str) -> EmbeddingRecord | None:
        async with self._sf() as db:
            row = await db.get(EmbeddingORM, embedding_id)
            return self._to_domain(row) if row is not None else None

    async def get_by_cache_key(self, cache_key: str) -> EmbeddingRecord | None:
        async with self._sf() as db:
            row = (
                await db.execute(select(EmbeddingORM).where(EmbeddingORM.cache_key == cache_key).limit(1))
            ).scalar_one_or_none()
            return self._to_domain(row) if row is not None else None

    async def get_many_by_ids(self, embedding_ids: list[str]) -> dict[str, EmbeddingRecord]:
        if not embedding_ids:
            return {}
        async with self._sf() as db:
            rows = (
                await db.execute(select(EmbeddingORM).where(EmbeddingORM.id.in_(embedding_ids)))
            ).scalars().all()
            return {row.id: self._to_domain(row) for row in rows}


class PostgresInvestigationRepository(InvestigationRepository):
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._sf = session_factory

    @staticmethod
    def _to_orm(inv: InvestigationRecord) -> InvestigationORM:
        return InvestigationORM(
            id=inv.id,
            owner_session_id=inv.owner_session_id,
            demo_session_id=inv.demo_session_id,
            source_report_id=inv.source_report_id,
            source_report_type=inv.source_report_type,
            status=inv.status,
            analysis_mode=inv.analysis_mode,
            total_candidates_scanned=inv.total_candidates_scanned,
            matches_found=inv.matches_found,
            steps=[s.model_dump(mode="json") for s in inv.steps],
            match_ids=list(inv.match_ids),
            started_at=inv.started_at,
            completed_at=inv.completed_at,
            duration_ms=inv.duration_ms,
            error_message=inv.error_message,
        )

    async def create(self, investigation: InvestigationRecord) -> InvestigationRecord:
        async with self._sf() as db, db.begin():
            db.add(self._to_orm(investigation))
        return investigation

    async def get(self, investigation_id: str) -> InvestigationRecord | None:
        async with self._sf() as db:
            row = await db.get(InvestigationORM, investigation_id)
            return _to_investigation(row) if row is not None else None

    async def update(self, investigation: InvestigationRecord) -> InvestigationRecord:
        async with self._sf() as db, db.begin():
            await db.merge(self._to_orm(investigation))
        return investigation

    async def list_for_session(
        self, session_id: str, *, limit: int = 20, offset: int = 0
    ) -> tuple[list[InvestigationRecord], int]:
        predicate = or_(
            InvestigationORM.owner_session_id == session_id,
            InvestigationORM.demo_session_id == session_id,
        )
        async with self._sf() as db:
            total = int(
                (await db.execute(select(func.count()).select_from(InvestigationORM).where(predicate))).scalar_one()
            )
            rows = (
                await db.execute(
                    select(InvestigationORM)
                    .where(predicate)
                    .order_by(InvestigationORM.started_at.desc())
                    .limit(limit)
                    .offset(offset)
                )
            ).scalars().all()
            return [_to_investigation(r) for r in rows], total

    async def delete_by_session(self, session_id: str) -> int:
        predicate = or_(
            InvestigationORM.owner_session_id == session_id,
            InvestigationORM.demo_session_id == session_id,
        )
        async with self._sf() as db, db.begin():
            result = await db.execute(delete(InvestigationORM).where(predicate))
            return int(result.rowcount or 0)


class PostgresMatchRepository(MatchRepository):
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._sf = session_factory

    async def upsert(self, match: MatchRecord) -> MatchRecord:
        stmt = (
            pg_insert(MatchORM)
            .values(
                id=match.id,
                demo_session_id=match.demo_session_id,
                investigation_id=match.investigation_id,
                lost_report_id=match.lost_report_id,
                found_report_id=match.found_report_id,
                lost_owner_session_id=match.lost_owner_session_id,
                found_owner_session_id=match.found_owner_session_id,
                overall_score=match.overall_score,
                evidence_coverage=match.evidence_coverage,
                semantic_score=match.semantic_score,
                visual_score=match.visual_score,
                geographical_score=match.geographical_score,
                temporal_score=match.temporal_score,
                distinctive_score=match.distinctive_score,
                distance_km=match.distance_km,
                components=[c.model_dump(mode="json") for c in match.components],
                supporting_evidence=list(match.supporting_evidence),
                contradictory_evidence=[c.model_dump(mode="json") for c in match.contradictory_evidence],
                missing_information=list(match.missing_information),
                explanation=match.explanation,
                explanation_mode=match.explanation_mode,
                recommended_action=match.recommended_action,
                status=match.status,
                created_at=match.created_at,
                updated_at=match.updated_at,
            )
            .on_conflict_do_update(
                constraint="uq_matches_lost_found_pair",
                set_={
                    "demo_session_id": match.demo_session_id,
                    "investigation_id": match.investigation_id,
                    "lost_owner_session_id": match.lost_owner_session_id,
                    "found_owner_session_id": match.found_owner_session_id,
                    "overall_score": match.overall_score,
                    "evidence_coverage": match.evidence_coverage,
                    "semantic_score": match.semantic_score,
                    "visual_score": match.visual_score,
                    "geographical_score": match.geographical_score,
                    "temporal_score": match.temporal_score,
                    "distinctive_score": match.distinctive_score,
                    "distance_km": match.distance_km,
                    "components": [c.model_dump(mode="json") for c in match.components],
                    "supporting_evidence": list(match.supporting_evidence),
                    "contradictory_evidence": [c.model_dump(mode="json") for c in match.contradictory_evidence],
                    "missing_information": list(match.missing_information),
                    "explanation": match.explanation,
                    "explanation_mode": match.explanation_mode,
                    "recommended_action": match.recommended_action,
                    "status": match.status,
                    "updated_at": match.updated_at,
                },
            )
            .returning(MatchORM)
        )
        async with self._sf() as db, db.begin():
            row = (await db.execute(stmt)).scalar_one()
            return _to_match(row)

    async def get(self, match_id: str) -> MatchRecord | None:
        async with self._sf() as db:
            row = await db.get(MatchORM, match_id)
            return _to_match(row) if row is not None else None

    async def list_for_session(
        self,
        session_id: str,
        *,
        report_id: str | None = None,
        min_score: float | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[MatchRecord], int]:
        conditions = [
            or_(MatchORM.demo_session_id.is_(None), MatchORM.demo_session_id == session_id),
            or_(
                MatchORM.lost_owner_session_id == session_id,
                MatchORM.found_owner_session_id == session_id,
                MatchORM.demo_session_id == session_id,
            ),
        ]
        if report_id:
            conditions.append(or_(MatchORM.lost_report_id == report_id, MatchORM.found_report_id == report_id))
        if min_score is not None:
            conditions.append(MatchORM.overall_score >= min_score)

        async with self._sf() as db:
            total = int((await db.execute(select(func.count()).select_from(MatchORM).where(*conditions))).scalar_one())
            rows = (
                await db.execute(
                    select(MatchORM)
                    .where(*conditions)
                    .order_by(MatchORM.overall_score.desc(), MatchORM.updated_at.desc())
                    .limit(limit)
                    .offset(offset)
                )
            ).scalars().all()
            return [_to_match(r) for r in rows], total

    async def delete_by_report_ids(self, report_ids: set[str]) -> int:
        if not report_ids:
            return 0
        async with self._sf() as db, db.begin():
            result = await db.execute(
                delete(MatchORM).where(
                    or_(MatchORM.lost_report_id.in_(report_ids), MatchORM.found_report_id.in_(report_ids))
                )
            )
            return int(result.rowcount or 0)


class PostgresClaimRepository(ClaimRepository):
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._sf = session_factory

    @staticmethod
    def _to_orm(claim: ClaimRecord) -> ClaimORM:
        return ClaimORM(
            id=claim.id,
            demo_session_id=claim.demo_session_id,
            match_id=claim.match_id,
            lost_report_id=claim.lost_report_id,
            found_report_id=claim.found_report_id,
            claimant_session_id=claim.claimant_session_id,
            finder_session_id=claim.finder_session_id,
            status=claim.status,
            claimant_note=claim.claimant_note,
            attempts_used=claim.attempts_used,
            max_attempts=claim.max_attempts,
            automated_verification_passed=claim.automated_verification_passed,
            question_evaluations=[q.model_dump(mode="json") for q in claim.question_evaluations],
            review_note=claim.review_note,
            handoff_note=claim.handoff_note,
            created_at=claim.created_at,
            updated_at=claim.updated_at,
            reviewed_at=claim.reviewed_at,
            recovered_at=claim.recovered_at,
        )

    async def create(self, claim: ClaimRecord) -> ClaimRecord:
        try:
            async with self._sf() as db, db.begin():
                db.add(self._to_orm(claim))
        except IntegrityError as exc:
            raise ConflictError("An active claim for this found item already exists.") from exc
        return claim

    async def get(self, claim_id: str) -> ClaimRecord | None:
        async with self._sf() as db:
            row = await db.get(ClaimORM, claim_id)
            return _to_claim(row) if row is not None else None

    async def list_for_session(
        self, session_id: str, *, limit: int = 20, offset: int = 0
    ) -> tuple[list[ClaimRecord], int]:
        predicate = or_(
            ClaimORM.claimant_session_id == session_id,
            ClaimORM.finder_session_id == session_id,
            ClaimORM.demo_session_id == session_id,
        )
        async with self._sf() as db:
            total = int((await db.execute(select(func.count()).select_from(ClaimORM).where(predicate))).scalar_one())
            rows = (
                await db.execute(
                    select(ClaimORM).where(predicate).order_by(ClaimORM.updated_at.desc()).limit(limit).offset(offset)
                )
            ).scalars().all()
            return [_to_claim(r) for r in rows], total

    async def find_active_claim(self, *, claimant_session_id: str, found_report_id: str) -> ClaimRecord | None:
        async with self._sf() as db:
            row = (
                await db.execute(
                    select(ClaimORM)
                    .where(
                        ClaimORM.claimant_session_id == claimant_session_id,
                        ClaimORM.found_report_id == found_report_id,
                        ClaimORM.status.in_(("pending", "under_review", "approved")),
                    )
                    .limit(1)
                )
            ).scalar_one_or_none()
            return _to_claim(row) if row is not None else None

    async def transition_review(
        self,
        *,
        claim_id: str,
        expected_statuses: set[str],
        new_status: str,
        review_note: str,
        reviewed_at: datetime,
    ) -> ClaimRecord | None:
        async with self._sf() as db, db.begin():
            row = (
                await db.execute(select(ClaimORM).where(ClaimORM.id == claim_id).with_for_update())
            ).scalar_one_or_none()
            if row is None or row.status not in expected_statuses:
                return None

            if new_status == "approved":
                existing_winner = (
                    await db.execute(
                        select(ClaimORM.id)
                        .where(
                            ClaimORM.found_report_id == row.found_report_id,
                            ClaimORM.status.in_(("approved", "recovered")),
                            ClaimORM.id != claim_id,
                        )
                        .with_for_update()
                        .limit(1)
                    )
                ).scalar_one_or_none()
                if existing_winner is not None:
                    return None

            row.status = new_status
            row.review_note = review_note
            row.reviewed_at = reviewed_at
            row.updated_at = reviewed_at

            match_status = "verified" if new_status == "approved" else "rejected"
            await db.execute(
                update(MatchORM)
                .where(MatchORM.id == row.match_id)
                .values(status=match_status, updated_at=reviewed_at)
            )
            return _to_claim(row)

    async def transition_recover_transaction(
        self,
        *,
        claim_id: str,
        handoff_note: str,
        recovered_at: datetime,
    ) -> ClaimRecord | None:
        async with self._sf() as db, db.begin():
            row = (
                await db.execute(select(ClaimORM).where(ClaimORM.id == claim_id).with_for_update())
            ).scalar_one_or_none()
            if row is None or row.status != "approved":
                return None

            row.status = "recovered"
            row.handoff_note = handoff_note
            row.recovered_at = recovered_at
            row.updated_at = recovered_at

            await db.execute(
                update(ReportORM)
                .where(ReportORM.id.in_((row.lost_report_id, row.found_report_id)))
                .values(status="recovered", updated_at=recovered_at)
            )
            await db.execute(
                update(MatchORM)
                .where(MatchORM.id == row.match_id)
                .values(status="recovered", updated_at=recovered_at)
            )
            await db.execute(
                update(ClaimORM)
                .where(
                    ClaimORM.found_report_id == row.found_report_id,
                    ClaimORM.id != claim_id,
                    ClaimORM.status.in_(("pending", "under_review")),
                )
                .values(
                    status="rejected",
                    review_note="Item was recovered by verified owner.",
                    updated_at=recovered_at,
                )
            )
            return _to_claim(row)

    async def update_attempt(self, claim: ClaimRecord) -> ClaimRecord:
        async with self._sf() as db, db.begin():
            await db.execute(
                update(ClaimORM)
                .where(ClaimORM.id == claim.id)
                .values(
                    attempts_used=claim.attempts_used,
                    automated_verification_passed=claim.automated_verification_passed,
                    question_evaluations=[q.model_dump(mode="json") for q in claim.question_evaluations],
                    updated_at=claim.updated_at,
                )
            )
        return claim

    async def delete_by_session(self, session_id: str) -> int:
        predicate = or_(
            ClaimORM.claimant_session_id == session_id,
            ClaimORM.finder_session_id == session_id,
            ClaimORM.demo_session_id == session_id,
        )
        async with self._sf() as db, db.begin():
            result = await db.execute(delete(ClaimORM).where(predicate))
            return int(result.rowcount or 0)


class PostgresNotificationRepository(NotificationRepository):
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._sf = session_factory

    async def create(self, notification: NotificationRecord) -> NotificationRecord:
        async with self._sf() as db, db.begin():
            db.add(
                NotificationORM(
                    id=notification.id,
                    session_id=notification.session_id,
                    title=notification.title,
                    message=notification.message,
                    kind=notification.kind,
                    related_id=notification.related_id,
                    read=notification.read,
                    created_at=notification.created_at,
                )
            )
        return notification

    async def list_for_session(
        self, session_id: str, *, limit: int = 25, offset: int = 0
    ) -> tuple[list[NotificationRecord], int]:
        async with self._sf() as db:
            total = int(
                (
                    await db.execute(
                        select(func.count())
                        .select_from(NotificationORM)
                        .where(NotificationORM.session_id == session_id)
                    )
                ).scalar_one()
            )
            rows = (
                await db.execute(
                    select(NotificationORM)
                    .where(NotificationORM.session_id == session_id)
                    .order_by(NotificationORM.created_at.desc())
                    .limit(limit)
                    .offset(offset)
                )
            ).scalars().all()
            return [_to_notification(r) for r in rows], total

    async def mark_read(self, notification_id: str, session_id: str) -> NotificationRecord | None:
        async with self._sf() as db, db.begin():
            row = (
                await db.execute(
                    update(NotificationORM)
                    .where(NotificationORM.id == notification_id, NotificationORM.session_id == session_id)
                    .values(read=True)
                    .returning(NotificationORM)
                )
            ).scalar_one_or_none()
            return _to_notification(row) if row is not None else None

    async def delete_by_session(self, session_id: str) -> int:
        async with self._sf() as db, db.begin():
            result = await db.execute(delete(NotificationORM).where(NotificationORM.session_id == session_id))
            return int(result.rowcount or 0)


class PostgresAuditEventRepository(AuditEventRepository):
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._sf = session_factory

    async def create(self, event: AuditEventRecord) -> AuditEventRecord:
        async with self._sf() as db, db.begin():
            db.add(
                AuditEventORM(
                    id=event.id,
                    session_id=event.session_id,
                    event_type=event.event_type,
                    summary=event.summary,
                    entity_type=event.entity_type,
                    entity_id=event.entity_id,
                    metadata_json=dict(event.metadata),
                    created_at=event.created_at,
                )
            )
        return event

    async def list_for_session(
        self, session_id: str, *, limit: int = 30, offset: int = 0
    ) -> tuple[list[AuditEventRecord], int]:
        async with self._sf() as db:
            total = int(
                (
                    await db.execute(
                        select(func.count()).select_from(AuditEventORM).where(AuditEventORM.session_id == session_id)
                    )
                ).scalar_one()
            )
            rows = (
                await db.execute(
                    select(AuditEventORM)
                    .where(AuditEventORM.session_id == session_id)
                    .order_by(AuditEventORM.created_at.desc())
                    .limit(limit)
                    .offset(offset)
                )
            ).scalars().all()
            return [_to_audit_event(r) for r in rows], total

    async def delete_by_session(self, session_id: str) -> int:
        async with self._sf() as db, db.begin():
            result = await db.execute(delete(AuditEventORM).where(AuditEventORM.session_id == session_id))
            return int(result.rowcount or 0)


class PostgresRateLimitRepository(RateLimitRepository):
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._sf = session_factory

    async def increment_counter(self, *, key: str, now: datetime, reset_at: datetime) -> int:
        insert_stmt = pg_insert(RateLimitORM).values(key=key, count=1, reset_at=reset_at)
        stmt = insert_stmt.on_conflict_do_update(
            index_elements=["key"],
            set_={
                "count": case((RateLimitORM.reset_at <= now, 1), else_=RateLimitORM.count + 1),
                "reset_at": case((RateLimitORM.reset_at <= now, reset_at), else_=RateLimitORM.reset_at),
            },
        ).returning(RateLimitORM.count)
        async with self._sf() as db, db.begin():
            count = (await db.execute(stmt)).scalar_one()
            return int(count)

    async def get_counter(self, *, key: str, now: datetime) -> int:
        async with self._sf() as db:
            row = await db.get(RateLimitORM, key)
            if row is None or _as_utc(row.reset_at) <= now:
                return 0
            return int(row.count)


def create_postgres_repositories(
    engine: AsyncEngine,
    session_factory: async_sessionmaker[AsyncSession],
) -> tuple[RepositoryRegistry, AsyncEngine]:
    """Instantiate PostgreSQL repositories sharing a bounded async connection pool."""
    registry = RepositoryRegistry(
        sessions=PostgresSessionRepository(session_factory),
        media=PostgresMediaRepository(session_factory),
        reports=PostgresReportRepository(session_factory),
        evidence_cache=PostgresEvidenceCacheRepository(session_factory),
        embeddings=PostgresEmbeddingRepository(session_factory),
        investigations=PostgresInvestigationRepository(session_factory),
        matches=PostgresMatchRepository(session_factory),
        claims=PostgresClaimRepository(session_factory),
        notifications=PostgresNotificationRepository(session_factory),
        audit_events=PostgresAuditEventRepository(session_factory),
        rate_limits=PostgresRateLimitRepository(session_factory),
        backend_name="postgres",
    )
    return registry, engine
