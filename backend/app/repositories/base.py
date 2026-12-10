"""Abstract repository interfaces following the repository pattern."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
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
from app.schemas.api import ReportStatus, ReportType


class SessionRepository(ABC):
    @abstractmethod
    async def create(self, session: SessionRecord) -> SessionRecord: ...

    @abstractmethod
    async def get(self, session_id: str) -> SessionRecord | None: ...

    @abstractmethod
    async def update(self, session: SessionRecord) -> SessionRecord: ...

    @abstractmethod
    async def delete(self, session_id: str) -> None: ...


class MediaRepository(ABC):
    @abstractmethod
    async def create(self, media: MediaRecord) -> MediaRecord: ...

    @abstractmethod
    async def get(self, media_id: str) -> MediaRecord | None: ...

    @abstractmethod
    async def delete_by_session(self, session_id: str) -> int: ...


class ReportRepository(ABC):
    @abstractmethod
    async def create(self, report: ReportRecord) -> ReportRecord: ...

    @abstractmethod
    async def get(self, report_id: str) -> ReportRecord | None: ...

    @abstractmethod
    async def update(self, report: ReportRecord) -> ReportRecord: ...

    @abstractmethod
    async def delete(self, report_id: str) -> bool: ...

    @abstractmethod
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
    ) -> tuple[list[ReportRecord], int]: ...

    @abstractmethod
    async def list_candidates(
        self,
        *,
        target_type: ReportType,
        demo_session_id: str | None,
        category: str | None = None,
        limit: int = 40,
    ) -> list[ReportRecord]: ...

    @abstractmethod
    async def delete_by_session(self, session_id: str, *, demo_only: bool = False) -> list[str]: ...


class EvidenceCacheRepository(ABC):
    @abstractmethod
    async def get(self, cache_key: str) -> EvidenceCacheRecord | None: ...

    @abstractmethod
    async def set(self, record: EvidenceCacheRecord) -> EvidenceCacheRecord: ...


class EmbeddingRepository(ABC):
    @abstractmethod
    async def save(self, record: EmbeddingRecord) -> EmbeddingRecord: ...

    @abstractmethod
    async def get(self, embedding_id: str) -> EmbeddingRecord | None: ...

    @abstractmethod
    async def get_by_cache_key(self, cache_key: str) -> EmbeddingRecord | None: ...

    @abstractmethod
    async def get_many_by_ids(self, embedding_ids: list[str]) -> dict[str, EmbeddingRecord]: ...


class InvestigationRepository(ABC):
    @abstractmethod
    async def create(self, investigation: InvestigationRecord) -> InvestigationRecord: ...

    @abstractmethod
    async def get(self, investigation_id: str) -> InvestigationRecord | None: ...

    @abstractmethod
    async def update(self, investigation: InvestigationRecord) -> InvestigationRecord: ...

    @abstractmethod
    async def list_for_session(
        self, session_id: str, *, limit: int = 20, offset: int = 0
    ) -> tuple[list[InvestigationRecord], int]: ...

    @abstractmethod
    async def delete_by_session(self, session_id: str) -> int: ...


class MatchRepository(ABC):
    @abstractmethod
    async def upsert(self, match: MatchRecord) -> MatchRecord: ...

    @abstractmethod
    async def get(self, match_id: str) -> MatchRecord | None: ...

    @abstractmethod
    async def list_for_session(
        self,
        session_id: str,
        *,
        report_id: str | None = None,
        min_score: float | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[MatchRecord], int]: ...

    @abstractmethod
    async def delete_by_report_ids(self, report_ids: set[str]) -> int: ...


class ClaimRepository(ABC):
    @abstractmethod
    async def create(self, claim: ClaimRecord) -> ClaimRecord: ...

    @abstractmethod
    async def get(self, claim_id: str) -> ClaimRecord | None: ...

    @abstractmethod
    async def list_for_session(
        self, session_id: str, *, limit: int = 20, offset: int = 0
    ) -> tuple[list[ClaimRecord], int]: ...

    @abstractmethod
    async def find_active_claim(self, *, claimant_session_id: str, found_report_id: str) -> ClaimRecord | None: ...

    @abstractmethod
    async def transition_review(
        self,
        *,
        claim_id: str,
        expected_statuses: set[str],
        new_status: str,
        review_note: str,
        reviewed_at: datetime,
    ) -> ClaimRecord | None: ...

    @abstractmethod
    async def transition_recover_transaction(
        self,
        *,
        claim_id: str,
        handoff_note: str,
        recovered_at: datetime,
    ) -> ClaimRecord | None: ...

    @abstractmethod
    async def update_attempt(self, claim: ClaimRecord) -> ClaimRecord: ...

    @abstractmethod
    async def delete_by_session(self, session_id: str) -> int: ...


class NotificationRepository(ABC):
    @abstractmethod
    async def create(self, notification: NotificationRecord) -> NotificationRecord: ...

    @abstractmethod
    async def list_for_session(
        self, session_id: str, *, limit: int = 25, offset: int = 0
    ) -> tuple[list[NotificationRecord], int]: ...

    @abstractmethod
    async def mark_read(self, notification_id: str, session_id: str) -> NotificationRecord | None: ...

    @abstractmethod
    async def delete_by_session(self, session_id: str) -> int: ...


class AuditEventRepository(ABC):
    @abstractmethod
    async def create(self, event: AuditEventRecord) -> AuditEventRecord: ...

    @abstractmethod
    async def list_for_session(
        self, session_id: str, *, limit: int = 30, offset: int = 0
    ) -> tuple[list[AuditEventRecord], int]: ...

    @abstractmethod
    async def delete_by_session(self, session_id: str) -> int: ...


class RateLimitRepository(ABC):
    @abstractmethod
    async def increment_counter(self, *, key: str, now: datetime, reset_at: datetime) -> int: ...

    @abstractmethod
    async def get_counter(self, *, key: str, now: datetime) -> int: ...


@dataclass
class RepositoryRegistry:
    """Bundled repositories injected across services."""

    sessions: SessionRepository
    media: MediaRepository
    reports: ReportRepository
    evidence_cache: EvidenceCacheRepository
    embeddings: EmbeddingRepository
    investigations: InvestigationRepository
    matches: MatchRepository
    claims: ClaimRepository
    notifications: NotificationRepository
    audit_events: AuditEventRepository
    rate_limits: RateLimitRepository
    backend_name: str
