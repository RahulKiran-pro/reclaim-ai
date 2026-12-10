"""In-memory repository implementations strictly for local development and automated testing."""

import asyncio
from datetime import datetime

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


class InMemorySessionRepository(SessionRepository):
    def __init__(self) -> None:
        self._items: dict[str, SessionRecord] = {}

    async def create(self, session: SessionRecord) -> SessionRecord:
        self._items[session.session_id] = session.model_copy(deep=True)
        return session

    async def get(self, session_id: str) -> SessionRecord | None:
        rec = self._items.get(session_id)
        return rec.model_copy(deep=True) if rec else None

    async def update(self, session: SessionRecord) -> SessionRecord:
        self._items[session.session_id] = session.model_copy(deep=True)
        return session

    async def delete(self, session_id: str) -> None:
        self._items.pop(session_id, None)


class InMemoryMediaRepository(MediaRepository):
    def __init__(self) -> None:
        self._items: dict[str, MediaRecord] = {}

    async def create(self, media: MediaRecord) -> MediaRecord:
        self._items[media.media_id] = media.model_copy(deep=True)
        return media

    async def get(self, media_id: str) -> MediaRecord | None:
        rec = self._items.get(media_id)
        return rec.model_copy(deep=True) if rec else None

    async def delete_by_session(self, session_id: str) -> int:
        to_delete = [mid for mid, m in self._items.items() if m.owner_session_id == session_id]
        for mid in to_delete:
            del self._items[mid]
        return len(to_delete)


class InMemoryReportRepository(ReportRepository):
    def __init__(self) -> None:
        self._items: dict[str, ReportRecord] = {}

    async def create(self, report: ReportRecord) -> ReportRecord:
        self._items[report.id] = report.model_copy(deep=True)
        return report

    async def get(self, report_id: str) -> ReportRecord | None:
        rec = self._items.get(report_id)
        return rec.model_copy(deep=True) if rec else None

    async def update(self, report: ReportRecord) -> ReportRecord:
        self._items[report.id] = report.model_copy(deep=True)
        return report

    async def delete(self, report_id: str) -> bool:
        return self._items.pop(report_id, None) is not None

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
        filtered: list[ReportRecord] = []
        for report in self._items.values():
            if report.demo_session_id is not None and (not include_demo or report.demo_session_id != viewer_session_id):
                continue
            if mine_only and report.owner_session_id != viewer_session_id:
                continue
            if report_type and report.report_type != report_type:
                continue
            if category and report.category.lower() != category.lower():
                continue
            if status and report.status != status:
                continue
            filtered.append(report.model_copy(deep=True))

        filtered.sort(key=lambda r: r.created_at, reverse=True)
        total = len(filtered)
        return filtered[offset : offset + limit], total

    async def list_candidates(
        self,
        *,
        target_type: ReportType,
        demo_session_id: str | None,
        category: str | None = None,
        limit: int = 40,
    ) -> list[ReportRecord]:
        results: list[ReportRecord] = []
        for report in self._items.values():
            if report.report_type != target_type:
                continue
            if report.status in ("recovered", "closed"):
                continue
            if demo_session_id is not None:
                if report.demo_session_id != demo_session_id:
                    continue
            elif report.demo_session_id is not None:
                continue
            results.append(report.model_copy(deep=True))

        # Prioritize matching category first while retaining cross-category recall up to bound.
        if category:
            cat_lower = category.lower()
            results.sort(
                key=lambda r: (r.category.lower() == cat_lower, r.created_at),
                reverse=True,
            )
        else:
            results.sort(key=lambda r: r.created_at, reverse=True)
        return results[:limit]

    async def delete_by_session(self, session_id: str, *, demo_only: bool = False) -> list[str]:
        deleted: list[str] = []
        for rid, r in list(self._items.items()):
            if demo_only:
                if r.demo_session_id == session_id:
                    deleted.append(rid)
                    del self._items[rid]
            elif r.owner_session_id == session_id or r.demo_session_id == session_id:
                deleted.append(rid)
                del self._items[rid]
        return deleted


class InMemoryEvidenceCacheRepository(EvidenceCacheRepository):
    def __init__(self) -> None:
        self._items: dict[str, EvidenceCacheRecord] = {}

    async def get(self, cache_key: str) -> EvidenceCacheRecord | None:
        rec = self._items.get(cache_key)
        return rec.model_copy(deep=True) if rec else None

    async def set(self, record: EvidenceCacheRecord) -> EvidenceCacheRecord:
        self._items[record.cache_key] = record.model_copy(deep=True)
        return record


class InMemoryEmbeddingRepository(EmbeddingRepository):
    def __init__(self) -> None:
        self._items: dict[str, EmbeddingRecord] = {}
        self._by_cache: dict[str, str] = {}

    async def save(self, record: EmbeddingRecord) -> EmbeddingRecord:
        copy = record.model_copy(deep=True)
        self._items[copy.id] = copy
        self._by_cache[copy.cache_key] = copy.id
        return record

    async def get(self, embedding_id: str) -> EmbeddingRecord | None:
        rec = self._items.get(embedding_id)
        return rec.model_copy(deep=True) if rec else None

    async def get_by_cache_key(self, cache_key: str) -> EmbeddingRecord | None:
        eid = self._by_cache.get(cache_key)
        if not eid:
            return None
        return await self.get(eid)

    async def get_many_by_ids(self, embedding_ids: list[str]) -> dict[str, EmbeddingRecord]:
        return {eid: self._items[eid].model_copy(deep=True) for eid in embedding_ids if eid in self._items}


class InMemoryInvestigationRepository(InvestigationRepository):
    def __init__(self) -> None:
        self._items: dict[str, InvestigationRecord] = {}

    async def create(self, investigation: InvestigationRecord) -> InvestigationRecord:
        self._items[investigation.id] = investigation.model_copy(deep=True)
        return investigation

    async def get(self, investigation_id: str) -> InvestigationRecord | None:
        rec = self._items.get(investigation_id)
        return rec.model_copy(deep=True) if rec else None

    async def update(self, investigation: InvestigationRecord) -> InvestigationRecord:
        self._items[investigation.id] = investigation.model_copy(deep=True)
        return investigation

    async def list_for_session(
        self, session_id: str, *, limit: int = 20, offset: int = 0
    ) -> tuple[list[InvestigationRecord], int]:
        rows = [
            inv.model_copy(deep=True)
            for inv in self._items.values()
            if inv.owner_session_id == session_id or inv.demo_session_id == session_id
        ]
        rows.sort(key=lambda i: i.started_at, reverse=True)
        return rows[offset : offset + limit], len(rows)

    async def delete_by_session(self, session_id: str) -> int:
        keys = [
            k for k, v in self._items.items() if v.owner_session_id == session_id or v.demo_session_id == session_id
        ]
        for k in keys:
            del self._items[k]
        return len(keys)


class InMemoryMatchRepository(MatchRepository):
    def __init__(self) -> None:
        self._items: dict[str, MatchRecord] = {}

    async def upsert(self, match: MatchRecord) -> MatchRecord:
        # Enforce deterministic pair uniqueness inside a scope
        for existing_id, existing in list(self._items.items()):
            if existing.lost_report_id == match.lost_report_id and existing.found_report_id == match.found_report_id:
                updated = match.model_copy(update={"id": existing_id, "created_at": existing.created_at})
                self._items[existing_id] = updated.model_copy(deep=True)
                return updated
        self._items[match.id] = match.model_copy(deep=True)
        return match

    async def get(self, match_id: str) -> MatchRecord | None:
        rec = self._items.get(match_id)
        return rec.model_copy(deep=True) if rec else None

    async def list_for_session(
        self,
        session_id: str,
        *,
        report_id: str | None = None,
        min_score: float | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[MatchRecord], int]:
        rows: list[MatchRecord] = []
        for m in self._items.values():
            if m.demo_session_id is not None and m.demo_session_id != session_id:
                continue
            if (
                m.lost_owner_session_id != session_id
                and m.found_owner_session_id != session_id
                and m.demo_session_id != session_id
            ):
                continue
            if report_id and report_id not in (m.lost_report_id, m.found_report_id):
                continue
            if min_score is not None and m.overall_score < min_score:
                continue
            rows.append(m.model_copy(deep=True))
        rows.sort(key=lambda m: (m.overall_score, m.updated_at), reverse=True)
        return rows[offset : offset + limit], len(rows)

    async def delete_by_report_ids(self, report_ids: set[str]) -> int:
        keys = [k for k, m in self._items.items() if m.lost_report_id in report_ids or m.found_report_id in report_ids]
        for k in keys:
            del self._items[k]
        return len(keys)


class InMemoryClaimRepository(ClaimRepository):
    def __init__(
        self,
        reports_repo: InMemoryReportRepository,
        matches_repo: InMemoryMatchRepository,
    ) -> None:
        self._items: dict[str, ClaimRecord] = {}
        self._reports_repo = reports_repo
        self._matches_repo = matches_repo
        self._lock = asyncio.Lock()

    async def create(self, claim: ClaimRecord) -> ClaimRecord:
        self._items[claim.id] = claim.model_copy(deep=True)
        return claim

    async def get(self, claim_id: str) -> ClaimRecord | None:
        rec = self._items.get(claim_id)
        return rec.model_copy(deep=True) if rec else None

    async def list_for_session(
        self, session_id: str, *, limit: int = 20, offset: int = 0
    ) -> tuple[list[ClaimRecord], int]:
        rows = [
            c.model_copy(deep=True)
            for c in self._items.values()
            if c.claimant_session_id == session_id
            or c.finder_session_id == session_id
            or c.demo_session_id == session_id
        ]
        rows.sort(key=lambda c: c.updated_at, reverse=True)
        return rows[offset : offset + limit], len(rows)

    async def find_active_claim(self, *, claimant_session_id: str, found_report_id: str) -> ClaimRecord | None:
        for claim in self._items.values():
            if (
                claim.claimant_session_id == claimant_session_id
                and claim.found_report_id == found_report_id
                and claim.status in ("pending", "under_review", "approved")
            ):
                return claim.model_copy(deep=True)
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
        async with self._lock:
            claim = self._items.get(claim_id)
            if not claim or claim.status not in expected_statuses:
                return None
            updated = claim.model_copy(
                update={
                    "status": new_status,
                    "review_note": review_note,
                    "reviewed_at": reviewed_at,
                    "updated_at": reviewed_at,
                }
            )
            self._items[claim_id] = updated
            if match := await self._matches_repo.get(claim.match_id):
                match_status = "verified" if new_status == "approved" else "rejected"
                await self._matches_repo.upsert(
                    match.model_copy(update={"status": match_status, "updated_at": reviewed_at})
                )
            return updated.model_copy(deep=True)

    async def transition_recover_transaction(
        self,
        *,
        claim_id: str,
        handoff_note: str,
        recovered_at: datetime,
    ) -> ClaimRecord | None:
        async with self._lock:
            claim = self._items.get(claim_id)
            if not claim or claim.status != "approved":
                return None
            updated = claim.model_copy(
                update={
                    "status": "recovered",
                    "handoff_note": handoff_note,
                    "recovered_at": recovered_at,
                    "updated_at": recovered_at,
                }
            )
            self._items[claim_id] = updated

            for rid in (claim.lost_report_id, claim.found_report_id):
                if report := await self._reports_repo.get(rid):
                    await self._reports_repo.update(
                        report.model_copy(update={"status": "recovered", "updated_at": recovered_at})
                    )

            if match := await self._matches_repo.get(claim.match_id):
                await self._matches_repo.upsert(
                    match.model_copy(update={"status": "recovered", "updated_at": recovered_at})
                )

            # Reject competing pending claims on the same found item atomically.
            for other_id, other in list(self._items.items()):
                if (
                    other_id != claim_id
                    and other.found_report_id == claim.found_report_id
                    and other.status in ("pending", "under_review")
                ):
                    self._items[other_id] = other.model_copy(
                        update={
                            "status": "rejected",
                            "review_note": "Item was recovered by verified owner.",
                            "updated_at": recovered_at,
                        }
                    )
            return updated.model_copy(deep=True)

    async def update_attempt(self, claim: ClaimRecord) -> ClaimRecord:
        self._items[claim.id] = claim.model_copy(deep=True)
        return claim

    async def delete_by_session(self, session_id: str) -> int:
        keys = [
            k
            for k, v in self._items.items()
            if v.claimant_session_id == session_id
            or v.finder_session_id == session_id
            or v.demo_session_id == session_id
        ]
        for k in keys:
            del self._items[k]
        return len(keys)


class InMemoryNotificationRepository(NotificationRepository):
    def __init__(self) -> None:
        self._items: dict[str, NotificationRecord] = {}

    async def create(self, notification: NotificationRecord) -> NotificationRecord:
        self._items[notification.id] = notification.model_copy(deep=True)
        return notification

    async def list_for_session(
        self, session_id: str, *, limit: int = 25, offset: int = 0
    ) -> tuple[list[NotificationRecord], int]:
        rows = [n.model_copy(deep=True) for n in self._items.values() if n.session_id == session_id]
        rows.sort(key=lambda n: n.created_at, reverse=True)
        return rows[offset : offset + limit], len(rows)

    async def mark_read(self, notification_id: str, session_id: str) -> NotificationRecord | None:
        rec = self._items.get(notification_id)
        if not rec or rec.session_id != session_id:
            return None
        updated = rec.model_copy(update={"read": True})
        self._items[notification_id] = updated
        return updated.model_copy(deep=True)

    async def delete_by_session(self, session_id: str) -> int:
        keys = [k for k, v in self._items.items() if v.session_id == session_id]
        for k in keys:
            del self._items[k]
        return len(keys)


class InMemoryAuditEventRepository(AuditEventRepository):
    def __init__(self) -> None:
        self._items: dict[str, AuditEventRecord] = {}

    async def create(self, event: AuditEventRecord) -> AuditEventRecord:
        self._items[event.id] = event.model_copy(deep=True)
        return event

    async def list_for_session(
        self, session_id: str, *, limit: int = 30, offset: int = 0
    ) -> tuple[list[AuditEventRecord], int]:
        rows = [e.model_copy(deep=True) for e in self._items.values() if e.session_id == session_id]
        rows.sort(key=lambda e: e.created_at, reverse=True)
        return rows[offset : offset + limit], len(rows)

    async def delete_by_session(self, session_id: str) -> int:
        keys = [k for k, v in self._items.items() if v.session_id == session_id]
        for k in keys:
            del self._items[k]
        return len(keys)


class InMemoryRateLimitRepository(RateLimitRepository):
    def __init__(self) -> None:
        self._counters: dict[str, tuple[int, datetime]] = {}
        self._lock = asyncio.Lock()

    async def increment_counter(self, *, key: str, now: datetime, reset_at: datetime) -> int:
        async with self._lock:
            existing = self._counters.get(key)
            if existing is None or existing[1] <= now:
                self._counters[key] = (1, reset_at)
                return 1
            count = existing[0] + 1
            self._counters[key] = (count, existing[1])
            return count

    async def get_counter(self, *, key: str, now: datetime) -> int:
        existing = self._counters.get(key)
        if existing is None or existing[1] <= now:
            return 0
        return existing[0]


def create_memory_repositories() -> RepositoryRegistry:
    reports = InMemoryReportRepository()
    matches = InMemoryMatchRepository()
    return RepositoryRegistry(
        sessions=InMemorySessionRepository(),
        media=InMemoryMediaRepository(),
        reports=reports,
        evidence_cache=InMemoryEvidenceCacheRepository(),
        embeddings=InMemoryEmbeddingRepository(),
        investigations=InMemoryInvestigationRepository(),
        matches=matches,
        claims=InMemoryClaimRepository(reports, matches),
        notifications=InMemoryNotificationRepository(),
        audit_events=InMemoryAuditEventRepository(),
        rate_limits=InMemoryRateLimitRepository(),
        backend_name="memory",
    )
