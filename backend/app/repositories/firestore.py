"""Google Cloud Firestore repository implementations for production persistence."""

from datetime import datetime
from typing import Any

from google.cloud import firestore
from google.cloud.firestore_v1 import AsyncClient, async_transactional
from google.cloud.firestore_v1.base_query import FieldFilter

from app.core.exceptions import ValidationAppError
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
from app.schemas.api import ReportStatus, ReportType


def _to_doc(model: Any) -> dict[str, Any]:
    return model.model_dump(mode="python")


class FirestoreSessionRepository(SessionRepository):
    def __init__(self, client: AsyncClient) -> None:
        self._col = client.collection("sessions")

    async def create(self, session: SessionRecord) -> SessionRecord:
        await self._col.document(session.session_id).set(_to_doc(session))
        return session

    async def get(self, session_id: str) -> SessionRecord | None:
        snap = await self._col.document(session_id).get()
        if not snap.exists:
            return None
        return SessionRecord.model_validate(snap.to_dict())

    async def update(self, session: SessionRecord) -> SessionRecord:
        await self._col.document(session.session_id).set(_to_doc(session))
        return session

    async def delete(self, session_id: str) -> None:
        await self._col.document(session_id).delete()


MAX_FIRESTORE_MEDIA_DOC_BYTES = 900_000


class FirestoreMediaRepository(MediaRepository):
    def __init__(self, client: AsyncClient) -> None:
        self._col = client.collection("media")

    async def create(self, media: MediaRecord) -> MediaRecord:
        doc = _to_doc(media)
        estimated_bytes = len(media.content_b64.encode("ascii")) + 512
        if estimated_bytes > MAX_FIRESTORE_MEDIA_DOC_BYTES:
            raise ValidationAppError("Encoded media document exceeds safe Firestore 1 MiB storage threshold.")
        await self._col.document(media.media_id).set(doc)
        return media

    async def get(self, media_id: str) -> MediaRecord | None:
        snap = await self._col.document(media_id).get()
        return MediaRecord.model_validate(snap.to_dict()) if snap.exists else None

    async def delete_by_session(self, session_id: str) -> int:
        docs = self._col.where(filter=FieldFilter("owner_session_id", "==", session_id)).stream()
        count = 0
        async for doc in docs:
            await doc.reference.delete()
            count += 1
        return count


class FirestoreReportRepository(ReportRepository):
    def __init__(self, client: AsyncClient) -> None:
        self._col = client.collection("reports")

    async def create(self, report: ReportRecord) -> ReportRecord:
        await self._col.document(report.id).set(_to_doc(report))
        return report

    async def get(self, report_id: str) -> ReportRecord | None:
        snap = await self._col.document(report_id).get()
        return ReportRecord.model_validate(snap.to_dict()) if snap.exists else None

    async def update(self, report: ReportRecord) -> ReportRecord:
        await self._col.document(report.id).set(_to_doc(report))
        return report

    async def delete(self, report_id: str) -> bool:
        ref = self._col.document(report_id)
        snap = await ref.get()
        if not snap.exists:
            return False
        await ref.delete()
        return True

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
        query: Any = self._col
        # Use single primary indexed predicate + created_at ordering to guarantee declared composite indexes.
        if mine_only:
            query = query.where(filter=FieldFilter("owner_session_id", "==", viewer_session_id))
        elif report_type:
            query = query.where(filter=FieldFilter("report_type", "==", report_type))
        elif status:
            query = query.where(filter=FieldFilter("status", "==", status))
        query = query.order_by("created_at", direction=firestore.Query.DESCENDING).limit(max(200, (offset + limit) * 4))

        rows: list[ReportRecord] = []
        async for doc in query.stream():
            report = ReportRecord.model_validate(doc.to_dict())
            if report.demo_session_id is not None and (not include_demo or report.demo_session_id != viewer_session_id):
                continue
            if mine_only and report.owner_session_id != viewer_session_id:
                continue
            if report_type and report.report_type != report_type:
                continue
            if status and report.status != status:
                continue
            if category and report.category.lower() != category.lower():
                continue
            rows.append(report)
        return rows[offset : offset + limit], len(rows)

    async def list_candidates(
        self,
        *,
        target_type: ReportType,
        demo_session_id: str | None,
        category: str | None = None,
        limit: int = 40,
    ) -> list[ReportRecord]:
        query = (
            self._col.where(filter=FieldFilter("report_type", "==", target_type))
            .where(filter=FieldFilter("demo_session_id", "==", demo_session_id))
            .order_by("created_at", direction=firestore.Query.DESCENDING)
            .limit(limit * 2)
        )
        results: list[ReportRecord] = []
        async for doc in query.stream():
            report = ReportRecord.model_validate(doc.to_dict())
            if report.status in ("recovered", "closed"):
                continue
            if report.demo_session_id != demo_session_id:
                continue
            results.append(report)
        if category:
            cat_lower = category.lower()
            results.sort(
                key=lambda r: (r.category.lower() == cat_lower, r.created_at),
                reverse=True,
            )
        return results[:limit]

    async def delete_by_session(self, session_id: str, *, demo_only: bool = False) -> list[str]:
        field = "demo_session_id" if demo_only else "owner_session_id"
        deleted: list[str] = []
        async for doc in self._col.where(filter=FieldFilter(field, "==", session_id)).stream():
            deleted.append(doc.id)
            await doc.reference.delete()
        return deleted


class FirestoreEvidenceCacheRepository(EvidenceCacheRepository):
    def __init__(self, client: AsyncClient) -> None:
        self._col = client.collection("evidence_cache")

    async def get(self, cache_key: str) -> EvidenceCacheRecord | None:
        snap = await self._col.document(cache_key).get()
        return EvidenceCacheRecord.model_validate(snap.to_dict()) if snap.exists else None

    async def set(self, record: EvidenceCacheRecord) -> EvidenceCacheRecord:
        await self._col.document(record.cache_key).set(_to_doc(record))
        return record


class FirestoreEmbeddingRepository(EmbeddingRepository):
    def __init__(self, client: AsyncClient) -> None:
        self._col = client.collection("embeddings")

    async def save(self, record: EmbeddingRecord) -> EmbeddingRecord:
        await self._col.document(record.id).set(_to_doc(record))
        return record

    async def get(self, embedding_id: str) -> EmbeddingRecord | None:
        snap = await self._col.document(embedding_id).get()
        return EmbeddingRecord.model_validate(snap.to_dict()) if snap.exists else None

    async def get_by_cache_key(self, cache_key: str) -> EmbeddingRecord | None:
        docs = self._col.where(filter=FieldFilter("cache_key", "==", cache_key)).limit(1).stream()
        async for doc in docs:
            return EmbeddingRecord.model_validate(doc.to_dict())
        return None

    async def get_many_by_ids(self, embedding_ids: list[str]) -> dict[str, EmbeddingRecord]:
        result: dict[str, EmbeddingRecord] = {}
        for eid in embedding_ids:
            rec = await self.get(eid)
            if rec:
                result[eid] = rec
        return result


class FirestoreInvestigationRepository(InvestigationRepository):
    def __init__(self, client: AsyncClient) -> None:
        self._col = client.collection("investigations")

    async def create(self, investigation: InvestigationRecord) -> InvestigationRecord:
        await self._col.document(investigation.id).set(_to_doc(investigation))
        return investigation

    async def get(self, investigation_id: str) -> InvestigationRecord | None:
        snap = await self._col.document(investigation_id).get()
        return InvestigationRecord.model_validate(snap.to_dict()) if snap.exists else None

    async def update(self, investigation: InvestigationRecord) -> InvestigationRecord:
        await self._col.document(investigation.id).set(_to_doc(investigation))
        return investigation

    async def list_for_session(
        self, session_id: str, *, limit: int = 20, offset: int = 0
    ) -> tuple[list[InvestigationRecord], int]:
        query = self._col.where(filter=FieldFilter("owner_session_id", "==", session_id)).order_by(
            "started_at", direction=firestore.Query.DESCENDING
        )
        rows = [InvestigationRecord.model_validate(doc.to_dict()) async for doc in query.stream()]
        return rows[offset : offset + limit], len(rows)

    async def delete_by_session(self, session_id: str) -> int:
        count = 0
        async for doc in self._col.where(filter=FieldFilter("owner_session_id", "==", session_id)).stream():
            await doc.reference.delete()
            count += 1
        return count


class FirestoreMatchRepository(MatchRepository):
    def __init__(self, client: AsyncClient) -> None:
        self._col = client.collection("matches")

    async def upsert(self, match: MatchRecord) -> MatchRecord:
        pair_id = f"{match.lost_report_id}__{match.found_report_id}"
        snap = await self._col.document(pair_id).get()
        if snap.exists:
            existing = MatchRecord.model_validate(snap.to_dict())
            updated = match.model_copy(update={"id": pair_id, "created_at": existing.created_at})
        else:
            updated = match.model_copy(update={"id": pair_id})
        await self._col.document(pair_id).set(_to_doc(updated))
        return updated

    async def get(self, match_id: str) -> MatchRecord | None:
        snap = await self._col.document(match_id).get()
        return MatchRecord.model_validate(snap.to_dict()) if snap.exists else None

    async def list_for_session(
        self,
        session_id: str,
        *,
        report_id: str | None = None,
        min_score: float | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[MatchRecord], int]:
        seen: dict[str, MatchRecord] = {}
        for field in ("lost_owner_session_id", "found_owner_session_id"):
            query = self._col.where(filter=FieldFilter(field, "==", session_id))
            async for doc in query.stream():
                m = MatchRecord.model_validate(doc.to_dict())
                if m.demo_session_id is not None and m.demo_session_id != session_id:
                    continue
                if report_id and report_id not in (m.lost_report_id, m.found_report_id):
                    continue
                if min_score is not None and m.overall_score < min_score:
                    continue
                seen[m.id] = m
        rows = sorted(seen.values(), key=lambda m: (m.overall_score, m.updated_at), reverse=True)
        return rows[offset : offset + limit], len(rows)

    async def delete_by_report_ids(self, report_ids: set[str]) -> int:
        if not report_ids:
            return 0
        deleted = 0
        for rid in report_ids:
            for field in ("lost_report_id", "found_report_id"):
                async for doc in self._col.where(filter=FieldFilter(field, "==", rid)).stream():
                    await doc.reference.delete()
                    deleted += 1
        return deleted


class FirestoreClaimRepository(ClaimRepository):
    def __init__(self, client: AsyncClient) -> None:
        self._client = client
        self._col = client.collection("claims")
        self._reports = client.collection("reports")
        self._matches = client.collection("matches")

    async def create(self, claim: ClaimRecord) -> ClaimRecord:
        await self._col.document(claim.id).set(_to_doc(claim))
        return claim

    async def get(self, claim_id: str) -> ClaimRecord | None:
        snap = await self._col.document(claim_id).get()
        return ClaimRecord.model_validate(snap.to_dict()) if snap.exists else None

    async def list_for_session(
        self, session_id: str, *, limit: int = 20, offset: int = 0
    ) -> tuple[list[ClaimRecord], int]:
        seen: dict[str, ClaimRecord] = {}
        for field in ("claimant_session_id", "finder_session_id"):
            async for doc in self._col.where(filter=FieldFilter(field, "==", session_id)).stream():
                c = ClaimRecord.model_validate(doc.to_dict())
                seen[c.id] = c
        rows = sorted(seen.values(), key=lambda c: c.updated_at, reverse=True)
        return rows[offset : offset + limit], len(rows)

    async def find_active_claim(self, *, claimant_session_id: str, found_report_id: str) -> ClaimRecord | None:
        query = self._col.where(filter=FieldFilter("claimant_session_id", "==", claimant_session_id)).where(
            filter=FieldFilter("found_report_id", "==", found_report_id)
        )
        async for doc in query.stream():
            c = ClaimRecord.model_validate(doc.to_dict())
            if c.status in ("pending", "under_review", "approved"):
                return c
        return None

    async def transition_review(
        self,
        *,
        claim_id: str,
        expected_statuses: set[str],
        new_status: str,
        review_note: str,
        reviewed_at: datetime,
    ) -> ClaimRecord | None:
        claim_ref = self._col.document(claim_id)
        transaction = self._client.transaction()

        @async_transactional
        async def _run(tx: Any) -> ClaimRecord | None:
            snap = await claim_ref.get(transaction=tx)
            if not snap.exists:
                return None
            claim = ClaimRecord.model_validate(snap.to_dict())
            if claim.status not in expected_statuses:
                return None
            updated = claim.model_copy(
                update={
                    "status": new_status,
                    "review_note": review_note,
                    "reviewed_at": reviewed_at,
                    "updated_at": reviewed_at,
                }
            )
            tx.set(claim_ref, _to_doc(updated))
            match_status = "verified" if new_status == "approved" else "rejected"
            tx.update(
                self._matches.document(claim.match_id),
                {"status": match_status, "updated_at": reviewed_at},
            )
            return updated

        return await _run(transaction)

    async def transition_recover_transaction(
        self,
        *,
        claim_id: str,
        handoff_note: str,
        recovered_at: datetime,
    ) -> ClaimRecord | None:
        claim_ref = self._col.document(claim_id)
        transaction = self._client.transaction()

        @async_transactional
        async def _run(tx: Any) -> ClaimRecord | None:
            snap = await claim_ref.get(transaction=tx)
            if not snap.exists:
                return None
            claim = ClaimRecord.model_validate(snap.to_dict())
            if claim.status != "approved":
                return None
            updated = claim.model_copy(
                update={
                    "status": "recovered",
                    "handoff_note": handoff_note,
                    "recovered_at": recovered_at,
                    "updated_at": recovered_at,
                }
            )
            tx.set(claim_ref, _to_doc(updated))
            tx.update(
                self._reports.document(claim.lost_report_id),
                {"status": "recovered", "updated_at": recovered_at},
            )
            tx.update(
                self._reports.document(claim.found_report_id),
                {"status": "recovered", "updated_at": recovered_at},
            )
            tx.update(
                self._matches.document(claim.match_id),
                {"status": "recovered", "updated_at": recovered_at},
            )
            return updated

        result = await _run(transaction)
        if result is not None:
            # Close competing claims outside transaction scan.
            async for doc in self._col.where(
                filter=FieldFilter("found_report_id", "==", result.found_report_id)
            ).stream():
                if doc.id == claim_id:
                    continue
                other = ClaimRecord.model_validate(doc.to_dict())
                if other.status in ("pending", "under_review"):
                    await doc.reference.update(
                        {
                            "status": "rejected",
                            "review_note": "Item was recovered by verified owner.",
                            "updated_at": recovered_at,
                        }
                    )
        return result

    async def update_attempt(self, claim: ClaimRecord) -> ClaimRecord:
        await self._col.document(claim.id).set(_to_doc(claim))
        return claim

    async def delete_by_session(self, session_id: str) -> int:
        deleted = 0
        for field in ("claimant_session_id", "finder_session_id"):
            async for doc in self._col.where(filter=FieldFilter(field, "==", session_id)).stream():
                await doc.reference.delete()
                deleted += 1
        return deleted


class FirestoreNotificationRepository(NotificationRepository):
    def __init__(self, client: AsyncClient) -> None:
        self._col = client.collection("notifications")

    async def create(self, notification: NotificationRecord) -> NotificationRecord:
        await self._col.document(notification.id).set(_to_doc(notification))
        return notification

    async def list_for_session(
        self, session_id: str, *, limit: int = 25, offset: int = 0
    ) -> tuple[list[NotificationRecord], int]:
        query = self._col.where(filter=FieldFilter("session_id", "==", session_id)).order_by(
            "created_at", direction=firestore.Query.DESCENDING
        )
        rows = [NotificationRecord.model_validate(doc.to_dict()) async for doc in query.stream()]
        return rows[offset : offset + limit], len(rows)

    async def mark_read(self, notification_id: str, session_id: str) -> NotificationRecord | None:
        ref = self._col.document(notification_id)
        snap = await ref.get()
        if not snap.exists:
            return None
        rec = NotificationRecord.model_validate(snap.to_dict())
        if rec.session_id != session_id:
            return None
        updated = rec.model_copy(update={"read": True})
        await ref.update({"read": True})
        return updated

    async def delete_by_session(self, session_id: str) -> int:
        count = 0
        async for doc in self._col.where(filter=FieldFilter("session_id", "==", session_id)).stream():
            await doc.reference.delete()
            count += 1
        return count


class FirestoreAuditEventRepository(AuditEventRepository):
    def __init__(self, client: AsyncClient) -> None:
        self._col = client.collection("audit_events")

    async def create(self, event: AuditEventRecord) -> AuditEventRecord:
        await self._col.document(event.id).set(_to_doc(event))
        return event

    async def list_for_session(
        self, session_id: str, *, limit: int = 30, offset: int = 0
    ) -> tuple[list[AuditEventRecord], int]:
        query = self._col.where(filter=FieldFilter("session_id", "==", session_id)).order_by(
            "created_at", direction=firestore.Query.DESCENDING
        )
        rows = [AuditEventRecord.model_validate(doc.to_dict()) async for doc in query.stream()]
        return rows[offset : offset + limit], len(rows)

    async def delete_by_session(self, session_id: str) -> int:
        count = 0
        async for doc in self._col.where(filter=FieldFilter("session_id", "==", session_id)).stream():
            await doc.reference.delete()
            count += 1
        return count


class FirestoreRateLimitRepository(RateLimitRepository):
    def __init__(self, client: AsyncClient) -> None:
        self._client = client
        self._col = client.collection("rate_limits")

    async def increment_counter(self, *, key: str, now: datetime, reset_at: datetime) -> int:
        doc_ref = self._col.document(key.replace("/", "_"))
        transaction = self._client.transaction()

        @async_transactional
        async def _run(tx: Any) -> int:
            snap = await doc_ref.get(transaction=tx)
            if not snap.exists:
                tx.set(doc_ref, {"count": 1, "reset_at": reset_at})
                return 1
            data = snap.to_dict() or {}
            existing_reset = data.get("reset_at")
            if existing_reset is None or existing_reset <= now:
                tx.set(doc_ref, {"count": 1, "reset_at": reset_at})
                return 1
            new_count = int(data.get("count", 0)) + 1
            tx.update(doc_ref, {"count": new_count})
            return new_count

        return await _run(transaction)

    async def get_counter(self, *, key: str, now: datetime) -> int:
        snap = await self._col.document(key.replace("/", "_")).get()
        if not snap.exists:
            return 0
        data = snap.to_dict() or {}
        existing_reset = data.get("reset_at")
        if existing_reset is None or existing_reset <= now:
            return 0
        return int(data.get("count", 0))


def create_firestore_repositories(project_id: str, database: str) -> RepositoryRegistry:
    client = firestore.AsyncClient(project=project_id or None, database=database)
    return RepositoryRegistry(
        sessions=FirestoreSessionRepository(client),
        media=FirestoreMediaRepository(client),
        reports=FirestoreReportRepository(client),
        evidence_cache=FirestoreEvidenceCacheRepository(client),
        embeddings=FirestoreEmbeddingRepository(client),
        investigations=FirestoreInvestigationRepository(client),
        matches=FirestoreMatchRepository(client),
        claims=FirestoreClaimRepository(client),
        notifications=FirestoreNotificationRepository(client),
        audit_events=FirestoreAuditEventRepository(client),
        rate_limits=FirestoreRateLimitRepository(client),
        backend_name="firestore",
    )
