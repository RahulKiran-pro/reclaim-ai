"""PostgreSQL repository, transactional concurrency, Alembic, and restart persistence integration tests."""

import asyncio
import os
import sys
from datetime import UTC, datetime, timedelta

import pytest
from app.core.config import Settings
from app.core.exceptions import ConflictError
from app.core.security import hash_verification_answer
from app.db.session import create_db_engine, create_session_factory
from app.main import create_app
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
from app.repositories.postgres import create_postgres_repositories
from app.schemas.api import ExtractedEvidence, VerificationQuestionStored
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from tests.conftest import make_test_image_bytes

TEST_POSTGRES_URL = os.getenv("TEST_POSTGRES_URL", "").strip()

pytestmark = pytest.mark.postgres


@pytest.fixture(scope="module")
def event_loop_policy():
    if sys.platform == "win32":
        return asyncio.WindowsSelectorEventLoopPolicy()
    return asyncio.DefaultEventLoopPolicy()


def _require_postgres_url() -> str:
    if not TEST_POSTGRES_URL:
        pytest.skip("TEST_POSTGRES_URL not set; skipping live PostgreSQL integration tests.")
    return TEST_POSTGRES_URL


async def _truncate_all(db_url: str) -> None:
    engine = create_db_engine(db_url)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                text(
                    "TRUNCATE TABLE sessions, media, reports, evidence_cache, embeddings, "
                    "investigations, matches, claims, notifications, audit_events, rate_limits CASCADE"
                )
            )
    finally:
        await engine.dispose()


async def test_postgres_repositories_crud_pagination_and_transactions():
    db_url = _require_postgres_url()
    await _truncate_all(db_url)

    engine = create_db_engine(db_url, pool_size=4, max_overflow=2)
    sf = create_session_factory(engine)
    repos, _ = create_postgres_repositories(engine, sf)
    now = datetime.now(UTC)
    try:
        # Sessions
        sess = SessionRecord(
            session_id="sess_pg_1",
            csrf_token="csrf_pg_1",
            created_at=now,
            expires_at=now + timedelta(hours=24),
            demo_initialized=False,
        )
        await repos.sessions.create(sess)
        loaded_sess = await repos.sessions.get("sess_pg_1")
        assert loaded_sess is not None
        assert loaded_sess.csrf_token == "csrf_pg_1"
        await repos.sessions.update(sess.model_copy(update={"demo_initialized": True}))
        assert (await repos.sessions.get("sess_pg_1")).demo_initialized is True  # type: ignore[union-attr]

        # Media
        media = MediaRecord(
            media_id="med_pg_1",
            owner_session_id="sess_pg_1",
            content_type="image/jpeg",
            content_b64="AQID",
            sha256="deadbeef" * 8,
            width=100,
            height=100,
            created_at=now,
        )
        await repos.media.create(media)
        assert (await repos.media.get("med_pg_1")).width == 100  # type: ignore[union-attr]

        # Evidence cache + Embeddings
        ev = ExtractedEvidence(category="backpack", brand="Peak Design", primary_color="black")
        await repos.evidence_cache.set(
            EvidenceCacheRecord(
                cache_key="ev_pg_1",
                model_identifier="fallback",
                analysis_mode="deterministic_fallback",
                evidence=ev,
                created_at=now,
            )
        )
        assert (await repos.evidence_cache.get("ev_pg_1")).evidence.brand == "Peak Design"  # type: ignore[union-attr]

        emb = await repos.embeddings.save(
            EmbeddingRecord(
                id="emb_pg_1",
                report_id="rep_lost_1",
                cache_key="emb_key_1",
                model_identifier="fallback-256",
                embedding_mode="deterministic_fallback",
                dimensions=3,
                vector=[0.1, 0.2, 0.3],
                created_at=now,
            )
        )
        assert (await repos.embeddings.get_by_cache_key("emb_key_1")).id == emb.id  # type: ignore[union-attr]
        assert "emb_pg_1" in await repos.embeddings.get_many_by_ids(["emb_pg_1"])

        # Reports + pagination + candidate category priority
        lost = ReportRecord(
            id="rep_lost_1",
            owner_session_id="sess_alice",
            report_type="lost",
            status="open",
            title="Lost Peak Design Backpack",
            category="backpack",
            description="Lost black Peak Design Everyday Backpack.",
            location_text="Terminal 2",
            event_time=now - timedelta(hours=4),
            confidential_details="Secret serial 123",
            created_at=now - timedelta(minutes=10),
            updated_at=now - timedelta(minutes=10),
        )
        found = ReportRecord(
            id="rep_found_1",
            owner_session_id="sess_bob",
            report_type="found",
            status="open",
            title="Found Black Backpack",
            category="backpack",
            description="Found black Peak Design bag at gate.",
            location_text="Terminal 2 Gate",
            event_time=now - timedelta(hours=2),
            verification_questions=[
                VerificationQuestionStored(
                    question_id="q1",
                    prompt="Tag initials?",
                    answer_hash=hash_verification_answer("RK"),
                )
            ],
            created_at=now - timedelta(minutes=5),
            updated_at=now - timedelta(minutes=5),
        )
        other_found = ReportRecord(
            id="rep_found_2",
            owner_session_id="sess_carol",
            report_type="found",
            status="open",
            title="Found Wallet",
            category="wallet",
            description="Found brown leather wallet.",
            location_text="Food court",
            event_time=now - timedelta(hours=1),
            created_at=now,
            updated_at=now,
        )
        await repos.reports.create(lost)
        await repos.reports.create(found)
        await repos.reports.create(other_found)

        page1, total = await repos.reports.list_reports(
            viewer_session_id="sess_alice", report_type="found", limit=1, offset=0
        )
        assert total == 2
        assert len(page1) == 1
        assert page1[0].id == "rep_found_2"

        cands = await repos.reports.list_candidates(
            target_type="found", demo_session_id=None, category="backpack", limit=10
        )
        assert [c.id for c in cands] == ["rep_found_1", "rep_found_2"]

        # Investigation & Match upsert preserving ID/created_at
        inv = InvestigationRecord(
            id="inv_pg_1",
            owner_session_id="sess_alice",
            source_report_id="rep_lost_1",
            source_report_type="lost",
            status="completed",
            analysis_mode="deterministic_fallback",
            total_candidates_scanned=2,
            matches_found=1,
            started_at=now,
            completed_at=now,
        )
        await repos.investigations.create(inv)
        invs, inv_total = await repos.investigations.list_for_session("sess_alice")
        assert inv_total == 1 and invs[0].id == "inv_pg_1"

        m1 = await repos.matches.upsert(
            MatchRecord(
                id="m_pg_1",
                investigation_id="inv_pg_1",
                lost_report_id="rep_lost_1",
                found_report_id="rep_found_1",
                lost_owner_session_id="sess_alice",
                found_owner_session_id="sess_bob",
                overall_score=0.88,
                evidence_coverage=0.9,
                explanation="Strong visual and temporal match.",
                recommended_action="Submit claim.",
                created_at=now - timedelta(minutes=2),
                updated_at=now - timedelta(minutes=2),
            )
        )
        m2 = await repos.matches.upsert(
            MatchRecord(
                id="m_pg_new_should_preserve_existing_id",
                investigation_id="inv_pg_1",
                lost_report_id="rep_lost_1",
                found_report_id="rep_found_1",
                lost_owner_session_id="sess_alice",
                found_owner_session_id="sess_bob",
                overall_score=0.92,
                evidence_coverage=0.95,
                explanation="Updated match score.",
                recommended_action="Submit claim.",
                created_at=now,
                updated_at=now,
            )
        )
        assert m2.id == m1.id
        assert m2.overall_score == 0.92

        # Claims + duplicate active claim guard + concurrent/competing approval prevention + atomic recovery
        c1 = ClaimRecord(
            id="claim_pg_1",
            match_id=m1.id,
            lost_report_id="rep_lost_1",
            found_report_id="rep_found_1",
            claimant_session_id="sess_alice",
            finder_session_id="sess_bob",
            status="under_review",
            claimant_note="My bag",
            created_at=now,
            updated_at=now,
        )
        c2 = ClaimRecord(
            id="claim_pg_2",
            match_id=m1.id,
            lost_report_id="rep_lost_1",
            found_report_id="rep_found_1",
            claimant_session_id="sess_dave",
            finder_session_id="sess_bob",
            status="under_review",
            claimant_note="No, my bag",
            created_at=now,
            updated_at=now,
        )
        await repos.claims.create(c1)
        await repos.claims.create(c2)

        with pytest.raises(ConflictError):
            await repos.claims.create(c1.model_copy(update={"id": "claim_pg_dup"}))

        approved = await repos.claims.transition_review(
            claim_id="claim_pg_1",
            expected_statuses={"pending", "under_review"},
            new_status="approved",
            review_note="Verified",
            reviewed_at=now,
        )
        assert approved is not None and approved.status == "approved"

        # Second competing approval on same found_report_id must be rejected atomically
        second_approval = await repos.claims.transition_review(
            claim_id="claim_pg_2",
            expected_statuses={"pending", "under_review"},
            new_status="approved",
            review_note="Should not succeed",
            reviewed_at=now,
        )
        assert second_approval is None

        recovered = await repos.claims.transition_recover_transaction(
            claim_id="claim_pg_1",
            handoff_note="Handed over at desk",
            recovered_at=now,
        )
        assert recovered is not None and recovered.status == "recovered"
        assert (await repos.reports.get("rep_lost_1")).status == "recovered"  # type: ignore[union-attr]
        assert (await repos.reports.get("rep_found_1")).status == "recovered"  # type: ignore[union-attr]
        assert (await repos.matches.get(m1.id)).status == "recovered"  # type: ignore[union-attr]
        assert (await repos.claims.get("claim_pg_2")).status == "rejected"  # type: ignore[union-attr]

        # Notifications & Audit events
        await repos.notifications.create(
            NotificationRecord(
                id="notif_pg_1",
                session_id="sess_alice",
                title="Recovered",
                message="Item recovered",
                kind="item_recovered",
                created_at=now,
            )
        )
        marked = await repos.notifications.mark_read("notif_pg_1", "sess_alice")
        assert marked is not None and marked.read is True

        await repos.audit_events.create(
            AuditEventRecord(
                id="aud_pg_1",
                session_id="sess_alice",
                event_type="item_recovered",
                summary="Completed",
                entity_type="claim",
                entity_id="claim_pg_1",
                created_at=now,
            )
        )
        audits, audit_total = await repos.audit_events.list_for_session("sess_alice")
        assert audit_total == 1 and audits[0].id == "aud_pg_1"

        # Persistent rate limiting + window reset
        assert await repos.rate_limits.increment_counter(key="k1", now=now, reset_at=now + timedelta(seconds=60)) == 1
        assert await repos.rate_limits.increment_counter(key="k1", now=now, reset_at=now + timedelta(seconds=60)) == 2
        assert await repos.rate_limits.get_counter(key="k1", now=now) == 2
        assert await repos.rate_limits.get_counter(key="k1", now=now + timedelta(seconds=120)) == 0
    finally:
        await engine.dispose()


async def test_postgres_restart_persistence_and_cross_session_authz():
    db_url = _require_postgres_url()
    await _truncate_all(db_url)

    settings = Settings(
        app_env="production",
        storage_backend="postgres",
        database_url=db_url,
        session_secret="prod-test-session-secret-more-than-32-chars",
        cors_origins="https://reclaim-ai.vercel.app",
        gemini_api_key="",
        max_verification_attempts_per_claim=3,
        max_verification_failures_window=3,
    )

    # Boot App Instance 1
    app1 = create_app(settings)
    alice1 = AsyncClient(transport=ASGITransport(app=app1), base_url="https://reclaim-ai.vercel.app")
    bob1 = AsyncClient(transport=ASGITransport(app=app1), base_url="https://reclaim-ai.vercel.app")
    try:
        ready = await alice1.get("/ready")
        assert ready.status_code == 200
        assert ready.json()["storage_backend"] == "postgres"
        assert ready.json()["database"] == "connected"

        s_a = await alice1.post("/api/v1/session")
        s_b = await bob1.post("/api/v1/session")
        assert s_a.status_code == 200 and s_b.status_code == 200
        csrf_a = s_a.json()["csrf_token"]
        csrf_b = s_b.json()["csrf_token"]
        cookies_a = dict(alice1.cookies)
        cookies_b = dict(bob1.cookies)

        # Verify Secure + HttpOnly flags on session cookie in production
        set_cookie_header = s_a.headers.get("set-cookie", "")
        assert "HttpOnly" in set_cookie_header
        assert "Secure" in set_cookie_header

        # Bob uploads sanitized photo & creates found report
        upload = await bob1.post(
            "/api/v1/media",
            files={"file": ("earbuds.jpg", make_test_image_bytes(), "image/jpeg")},
            headers={"X-CSRF-Token": csrf_b},
        )
        assert upload.status_code == 201
        media_id = upload.json()["media_id"]

        now_iso = datetime.now(UTC).isoformat()
        found_resp = await bob1.post(
            "/api/v1/reports",
            json={
                "report_type": "found",
                "title": "Found Silver Sony Earbuds",
                "category": "earbuds",
                "description": "Silver Sony WF-1000XM5 earbuds found near Library Desk.",
                "brand": "Sony",
                "primary_color": "silver",
                "location_text": "Central Library",
                "event_time": now_iso,
                "media_ids": [media_id],
                "confidential_details": "BOB_PRIVATE_NOTE",
                "verification_questions": [
                    {"prompt": "What sticker is on the case?", "expected_answer": "Blue Comet"}
                ],
            },
            headers={"X-CSRF-Token": csrf_b},
        )
        assert found_resp.status_code == 201
        found_id = found_resp.json()["report"]["id"]
        q_id = found_resp.json()["report"]["verification_questions"][0]["question_id"]

        # Alice creates lost report -> auto-investigates and finds match
        lost_resp = await alice1.post(
            "/api/v1/reports",
            json={
                "report_type": "lost",
                "title": "Lost Silver Sony Earbuds",
                "category": "earbuds",
                "description": "Silver Sony WF-1000XM5 earbuds lost near Central Library.",
                "brand": "Sony",
                "primary_color": "silver",
                "location_text": "Central Library",
                "event_time": now_iso,
                "confidential_details": "ALICE_PRIVATE_SERIAL",
            },
            headers={"X-CSRF-Token": csrf_a},
        )
        assert lost_resp.status_code == 201
        match_id = lost_resp.json()["investigation"]["matches"][0]["id"]
    finally:
        await alice1.aclose()
        await bob1.aclose()
        if app1.state.container.db_engine is not None:
            await app1.state.container.db_engine.dispose()

    # Boot App Instance 2 (simulates full Render service restart with fresh connection pool)
    app2 = create_app(settings)
    alice2 = AsyncClient(transport=ASGITransport(app=app2), base_url="https://reclaim-ai.vercel.app", cookies=cookies_a)
    bob2 = AsyncClient(transport=ASGITransport(app=app2), base_url="https://reclaim-ai.vercel.app", cookies=cookies_b)
    try:
        # Sessions, media, and reports survive restart
        assert (await alice2.get("/api/v1/session")).status_code == 200
        media_fetch = await alice2.get(f"/api/v1/media/{media_id}")
        assert media_fetch.status_code == 200 and media_fetch.headers["content-type"] == "image/jpeg"

        # Cross-session authorization persists after restart
        alice_view_found = await alice2.get(f"/api/v1/reports/{found_id}")
        assert alice_view_found.status_code == 200
        assert "BOB_PRIVATE_NOTE" not in alice_view_found.text
        assert "Blue Comet" not in alice_view_found.text

        # Alice submits claim with correct answer after restart
        claim_resp = await alice2.post(
            "/api/v1/claims",
            json={
                "match_id": match_id,
                "claimant_note": "Has Blue Comet sticker",
                "answers": [{"question_id": q_id, "answer": "blue comet"}],
            },
            headers={"X-CSRF-Token": csrf_a},
        )
        assert claim_resp.status_code == 201
        claim_id = claim_resp.json()["id"]
        assert claim_resp.json()["automated_verification_passed"] is True

        # Alice cannot self-approve
        assert (
            await alice2.post(
                f"/api/v1/claims/{claim_id}/review",
                json={"decision": "approve"},
                headers={"X-CSRF-Token": csrf_a},
            )
        ).status_code == 403

        # Bob approves & confirms recovery
        approve_resp = await bob2.post(
            f"/api/v1/claims/{claim_id}/review",
            json={"decision": "approve", "review_note": "Sticker matched."},
            headers={"X-CSRF-Token": csrf_b},
        )
        assert approve_resp.status_code == 200 and approve_resp.json()["status"] == "approved"

        recover_resp = await bob2.post(
            f"/api/v1/claims/{claim_id}/recover",
            json={"handoff_note": "Picked up at library."},
            headers={"X-CSRF-Token": csrf_b},
        )
        assert recover_resp.status_code == 200 and recover_resp.json()["status"] == "recovered"

        # Session deletion cleans PostgreSQL rows
        del_resp = await alice2.delete("/api/v1/session/data", headers={"X-CSRF-Token": csrf_a})
        assert del_resp.status_code == 200
        assert del_resp.json()["deleted"] is True
        assert (await alice2.get("/api/v1/session")).status_code == 401
    finally:
        await alice2.aclose()
        await bob2.aclose()
        if app2.state.container.db_engine is not None:
            await app2.state.container.db_engine.dispose()
