"""Comprehensive tests for Firestore repositories, transactions, size caps, composite indexes, and optional emulator."""

import asyncio
import json
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from app.core.exceptions import ValidationAppError
from app.core.security import hash_verification_answer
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
from app.repositories.firestore import (
    FirestoreAuditEventRepository,
    FirestoreClaimRepository,
    FirestoreEmbeddingRepository,
    FirestoreEvidenceCacheRepository,
    FirestoreInvestigationRepository,
    FirestoreMatchRepository,
    FirestoreMediaRepository,
    FirestoreNotificationRepository,
    FirestoreRateLimitRepository,
    FirestoreReportRepository,
    FirestoreSessionRepository,
    create_firestore_repositories,
)
from app.schemas.api import ExtractedEvidence, VerificationQuestionStored


class _FakeSnapshot:
    def __init__(self, doc_id: str, data: dict | None) -> None:
        self.id = doc_id
        self._data = data
        self.exists = data is not None
        self.reference = None

    def to_dict(self) -> dict | None:
        return dict(self._data) if self._data is not None else None


class _FakeDocRef:
    def __init__(self, store: dict[str, dict], doc_id: str) -> None:
        self._store = store
        self.id = doc_id

    async def set(self, data: dict) -> None:
        encoded_size = len(json.dumps(data, default=str).encode("utf-8"))
        if encoded_size > 1_048_576:
            raise ValueError(f"Document exceeds Firestore 1 MiB cap ({encoded_size} bytes)")
        self._store[self.id] = dict(data)

    async def update(self, fields: dict) -> None:
        if self.id not in self._store:
            raise KeyError(f"Missing document {self.id}")
        self._store[self.id].update(fields)

    async def get(self, transaction=None) -> _FakeSnapshot:
        del transaction
        snap = _FakeSnapshot(self.id, self._store.get(self.id))
        snap.reference = self
        return snap

    async def delete(self) -> None:
        self._store.pop(self.id, None)


class _FakeQuery:
    def __init__(
        self,
        collection_name: str,
        store: dict[str, dict],
        filters: list[tuple[str, str, object]] | None = None,
        order_field: str | None = None,
        order_desc: bool = False,
        limit_n: int | None = None,
    ) -> None:
        self._col = collection_name
        self._store = store
        self._filters = filters or []
        self._order_field = order_field
        self._order_desc = order_desc
        self._limit = limit_n

    def where(self, *, filter) -> "_FakeQuery":
        return _FakeQuery(
            self._col,
            self._store,
            [*self._filters, (filter.field_path, filter.op_string, filter.value)],
            self._order_field,
            self._order_desc,
            self._limit,
        )

    def order_by(self, field_path: str, direction=None) -> "_FakeQuery":
        desc = str(direction).upper().endswith("DESCENDING")
        return _FakeQuery(self._col, self._store, self._filters, field_path, desc, self._limit)

    def limit(self, count: int) -> "_FakeQuery":
        return _FakeQuery(
            self._col,
            self._store,
            self._filters,
            self._order_field,
            self._order_desc,
            count,
        )

    async def stream(self):
        rows = []
        for doc_id, data in list(self._store.items()):
            matched = True
            for field, op, val in self._filters:
                op_name = getattr(op, "name", str(op))
                if op_name == "IS_NULL":
                    if data.get(field) is not None:
                        matched = False
                        break
                elif op_name in ("EQUAL", "==") and data.get(field) != val:
                    matched = False
                    break
            if matched:
                snap = _FakeSnapshot(doc_id, data)
                snap.reference = _FakeDocRef(self._store, doc_id)
                rows.append(snap)
        if self._order_field:
            rows.sort(
                key=lambda s: s.to_dict()[self._order_field],
                reverse=self._order_desc,
            )
        if self._limit is not None:
            rows = rows[: self._limit]
        for row in rows:
            yield row


class _FakeCollection(_FakeQuery):
    def __init__(self, name: str, store: dict[str, dict]) -> None:
        super().__init__(name, store)

    def document(self, doc_id: str) -> _FakeDocRef:
        return _FakeDocRef(self._store, doc_id)


class _FakeTransaction:
    def __init__(self, lock: asyncio.Lock) -> None:
        self._lock = lock
        self._ops: list[tuple[str, _FakeDocRef, dict]] = []
        self._id = 1
        self._max_attempts = 1
        self._read_only = False

    @property
    def in_progress(self) -> bool:
        return True

    async def _begin(self, retry_id=None) -> None:
        del retry_id

    async def _commit(self) -> None:
        for op, ref, payload in self._ops:
            if op == "set":
                await ref.set(payload)
            elif op == "update":
                await ref.update(payload)

    async def _rollback(self) -> None:
        self._ops.clear()

    def _clean_up(self) -> None:
        self._ops.clear()

    def set(self, ref: _FakeDocRef, data: dict) -> None:
        self._ops.append(("set", ref, data))

    def update(self, ref: _FakeDocRef, data: dict) -> None:
        self._ops.append(("update", ref, data))


class _FakeAsyncFirestoreClient:
    def __init__(self) -> None:
        self._collections: dict[str, dict[str, dict]] = {}
        self._tx_lock = asyncio.Lock()

    def collection(self, name: str) -> _FakeCollection:
        store = self._collections.setdefault(name, {})
        return _FakeCollection(name, store)

    def transaction(self) -> _FakeTransaction:
        return _FakeTransaction(self._tx_lock)


async def test_firestore_repositories_full_lifecycle_and_transactions():
    client = _FakeAsyncFirestoreClient()
    sessions = FirestoreSessionRepository(client)  # type: ignore[arg-type]
    media_repo = FirestoreMediaRepository(client)  # type: ignore[arg-type]
    reports = FirestoreReportRepository(client)  # type: ignore[arg-type]
    ev_cache = FirestoreEvidenceCacheRepository(client)  # type: ignore[arg-type]
    emb_repo = FirestoreEmbeddingRepository(client)  # type: ignore[arg-type]
    invs = FirestoreInvestigationRepository(client)  # type: ignore[arg-type]
    matches = FirestoreMatchRepository(client)  # type: ignore[arg-type]
    claims = FirestoreClaimRepository(client)  # type: ignore[arg-type]
    notifs = FirestoreNotificationRepository(client)  # type: ignore[arg-type]
    audits = FirestoreAuditEventRepository(client)  # type: ignore[arg-type]
    rate_limits = FirestoreRateLimitRepository(client)  # type: ignore[arg-type]

    now = datetime.now(UTC)

    # 1. Session CRUD
    sess = SessionRecord(
        session_id="sess_fs_1",
        csrf_token="csrf_1",
        expires_at=now + timedelta(hours=24),
    )
    await sessions.create(sess)
    assert (await sessions.get("sess_fs_1")) is not None
    await sessions.update(sess.model_copy(update={"demo_initialized": True}))
    assert (await sessions.get("sess_fs_1")).demo_initialized is True  # type: ignore[union-attr]

    # 2. Media CRUD + 1 MiB safe boundary enforcement
    ok_media = MediaRecord(
        media_id="med_ok",
        owner_session_id="sess_fs_1",
        content_type="image/jpeg",
        content_b64="abc123",
        sha256="sha1",
        width=100,
        height=100,
    )
    await media_repo.create(ok_media)
    assert (await media_repo.get("med_ok")) is not None

    huge_media = ok_media.model_copy(update={"media_id": "med_huge", "content_b64": "A" * 950_000})
    with pytest.raises(ValidationAppError, match="1 MiB"):
        await media_repo.create(huge_media)

    # 3. Reports CRUD, pagination, filtering, candidate isolation
    lost = ReportRecord(
        id="rep_fs_lost",
        owner_session_id="sess_fs_1",
        report_type="lost",
        title="Lost Backpack",
        category="backpack",
        description="Black nylon backpack lost in library.",
        location_text="Library",
        event_time=now - timedelta(hours=5),
        confidential_details="Secret serial 123",
    )
    found = ReportRecord(
        id="rep_fs_found",
        owner_session_id="sess_fs_2",
        report_type="found",
        title="Found Backpack",
        category="backpack",
        description="Black nylon backpack found at library desk.",
        location_text="Library Desk",
        event_time=now - timedelta(hours=2),
        verification_questions=[
            VerificationQuestionStored(
                question_id="q1",
                prompt="Sticker?",
                answer_hash=hash_verification_answer("Mars Rover"),
            )
        ],
    )
    demo_found = found.model_copy(update={"id": "rep_fs_demo", "demo_session_id": "sess_demo_only"})
    await reports.create(lost)
    await reports.create(found)
    await reports.create(demo_found)

    page_rows, total = await reports.list_reports(
        viewer_session_id="sess_fs_1",
        report_type="lost",
        mine_only=True,
        limit=10,
        offset=0,
    )
    assert total == 1 and page_rows[0].id == "rep_fs_lost"

    cands = await reports.list_candidates(target_type="found", demo_session_id=None, category="backpack", limit=10)
    assert [c.id for c in cands] == ["rep_fs_found"]

    # 4. Cache & Embeddings
    await ev_cache.set(
        EvidenceCacheRecord(
            cache_key="ev_1",
            model_identifier="m1",
            analysis_mode="deterministic_fallback",
            evidence=ExtractedEvidence(category="backpack"),
        )
    )
    assert (await ev_cache.get("ev_1")) is not None

    emb = EmbeddingRecord(
        id="emb_1",
        report_id=lost.id,
        cache_key="emb_key_1",
        model_identifier="m1",
        embedding_mode="deterministic_fallback",
        dimensions=3,
        vector=[1.0, 0.0, 0.0],
    )
    await emb_repo.save(emb)
    assert (await emb_repo.get_by_cache_key("emb_key_1")) is not None
    assert "emb_1" in (await emb_repo.get_many_by_ids(["emb_1", "missing"]))

    # 5. Investigation & Match upsert/list
    inv = InvestigationRecord(
        id="inv_fs_1",
        owner_session_id="sess_fs_1",
        source_report_id=lost.id,
        source_report_type="lost",
    )
    await invs.create(inv)
    await invs.update(inv.model_copy(update={"status": "completed", "matches_found": 1}))
    inv_rows, inv_total = await invs.list_for_session("sess_fs_1")
    assert inv_total == 1 and inv_rows[0].status == "completed"

    match = await matches.upsert(
        MatchRecord(
            id="temp_id",
            investigation_id=inv.id,
            lost_report_id=lost.id,
            found_report_id=found.id,
            lost_owner_session_id="sess_fs_1",
            found_owner_session_id="sess_fs_2",
            overall_score=0.88,
            evidence_coverage=0.90,
            explanation="Strong match",
            recommended_action="Claim",
        )
    )
    assert match.id == f"{lost.id}__{found.id}"
    m_rows, m_total = await matches.list_for_session("sess_fs_2", min_score=0.5)
    assert m_total == 1 and m_rows[0].id == match.id

    # 6. Claims, duplicate lookup, concurrent review conflict & recovery transaction
    c1 = ClaimRecord(
        id="claim_fs_1",
        match_id=match.id,
        lost_report_id=lost.id,
        found_report_id=found.id,
        claimant_session_id="sess_fs_1",
        finder_session_id="sess_fs_2",
        status="under_review",
        automated_verification_passed=True,
    )
    c2_competing = c1.model_copy(update={"id": "claim_fs_2", "claimant_session_id": "sess_fs_3"})
    await claims.create(c1)
    await claims.create(c2_competing)

    active = await claims.find_active_claim(claimant_session_id="sess_fs_1", found_report_id=found.id)
    assert active is not None and active.id == "claim_fs_1"

    approved = await claims.transition_review(
        claim_id="claim_fs_1",
        expected_statuses={"pending", "under_review"},
        new_status="approved",
        review_note="Approved",
        reviewed_at=now,
    )
    assert approved is not None and approved.status == "approved"

    # Second concurrent review must fail cleanly returning None
    second_review = await claims.transition_review(
        claim_id="claim_fs_1",
        expected_statuses={"pending", "under_review"},
        new_status="rejected",
        review_note="Late",
        reviewed_at=now,
    )
    assert second_review is None

    recovered = await claims.transition_recover_transaction(
        claim_id="claim_fs_1", handoff_note="Done", recovered_at=now
    )
    assert recovered is not None and recovered.status == "recovered"
    assert (await reports.get(lost.id)).status == "recovered"  # type: ignore[union-attr]
    assert (await reports.get(found.id)).status == "recovered"  # type: ignore[union-attr]
    assert (await claims.get("claim_fs_2")).status == "rejected"  # type: ignore[union-attr]

    # 7. Notifications, Audit events, Rate limits, and Session Deletion
    await notifs.create(
        NotificationRecord(
            id="n_1",
            session_id="sess_fs_1",
            title="Recovered",
            message="Item recovered",
            kind="item_recovered",
        )
    )
    assert (await notifs.mark_read("n_1", "sess_fs_1")).read is True  # type: ignore[union-attr]
    await audits.create(
        AuditEventRecord(
            id="a_1",
            session_id="sess_fs_1",
            event_type="recovered",
            summary="Recovered item",
            entity_type="claim",
            entity_id="claim_fs_1",
        )
    )
    assert await rate_limits.increment_counter(key="k/1", now=now, reset_at=now + timedelta(minutes=5)) == 1
    assert await rate_limits.increment_counter(key="k/1", now=now, reset_at=now + timedelta(minutes=5)) == 2
    assert await rate_limits.get_counter(key="k/1", now=now) == 2

    deleted_ids = await reports.delete_by_session("sess_fs_1")
    assert deleted_ids == ["rep_fs_lost"]
    assert await matches.delete_by_report_ids(set(deleted_ids)) == 1
    assert await claims.delete_by_session("sess_fs_1") == 1
    assert await invs.delete_by_session("sess_fs_1") == 1
    assert await media_repo.delete_by_session("sess_fs_1") == 1
    assert await notifs.delete_by_session("sess_fs_1") == 1
    assert await audits.delete_by_session("sess_fs_1") == 1
    await sessions.delete("sess_fs_1")
    assert await sessions.get("sess_fs_1") is None


def test_firestore_indexes_manifest_is_valid_json():
    index_file = Path(__file__).resolve().parents[3] / "scripts" / "firestore.indexes.json"
    data = json.loads(index_file.read_text(encoding="utf-8"))
    collections = {idx["collectionGroup"] for idx in data["indexes"]}
    assert {"reports", "claims", "investigations", "notifications", "audit_events"} <= collections
    override_fields = {(o["collectionGroup"], o["fieldPath"]) for o in data["fieldOverrides"]}
    assert ("media", "content_b64") in override_fields
    assert ("embeddings", "vector") in override_fields


@pytest.mark.firestore_emulator
async def test_optional_firestore_emulator_roundtrip():
    if not os.getenv("FIRESTORE_EMULATOR_HOST", "").strip():
        pytest.skip("FIRESTORE_EMULATOR_HOST not configured.")
    repos = create_firestore_repositories(
        os.getenv("GOOGLE_CLOUD_PROJECT", "reclaim-emulator-test"),
        "(default)",
    )
    now = datetime.now(UTC)
    s = SessionRecord(
        session_id="sess_emu_1",
        csrf_token="csrf_emu",
        expires_at=now + timedelta(hours=1),
    )
    await repos.sessions.create(s)
    got = await repos.sessions.get("sess_emu_1")
    assert got is not None and got.session_id == "sess_emu_1"
    await repos.sessions.delete("sess_emu_1")
