"""Hardening tests for AI cache separation across modes, timeout handling, and self-recovery guards."""

from datetime import UTC, datetime

from app.core.config import Settings
from app.models.domain import ReportRecord
from app.repositories.memory import InMemoryEmbeddingRepository, InMemoryEvidenceCacheRepository
from app.schemas.api import ExtractedEvidence
from app.services.ai.base import (
    AIProvider,
    DetectiveOutput,
    EmbeddingOutput,
    RawExtractionOutput,
)
from app.services.ai.fallback_provider import FallbackAIProvider
from app.services.ai.gemini_provider import GeminiAIProvider
from app.services.ai.service import AIService
from tests.conftest import build_test_app, open_authed_client


class _SwitchingAIProvider(AIProvider):
    """Simulates transient failure followed by recovery to verify fallback never shadows live Gemini."""

    def __init__(self) -> None:
        self.live_enabled = False
        self.embed_calls = 0

    async def extract_evidence(self, *, title, description, category_hint, images):
        if not self.live_enabled:
            return RawExtractionOutput(
                evidence=ExtractedEvidence(category=category_hint or "backpack"),
                suggested_title=title,
                suggested_description=description,
                analysis_mode="deterministic_fallback",
                model_identifier="deterministic-fallback-v1",
                provider_status="provider_unavailable",
                provider_warning="Upstream unavailable",
            )
        return RawExtractionOutput(
            evidence=ExtractedEvidence(category=category_hint or "backpack", brand="Peak Design"),
            suggested_title=title,
            suggested_description=description,
            analysis_mode="gemini_live",
            model_identifier="gemini-2.5-flash",
            provider_status="live_gemini",
        )

    async def generate_embedding(self, *, text):
        self.embed_calls += 1
        if not self.live_enabled:
            return EmbeddingOutput(
                vector=[1.0, 0.0],
                embedding_mode="deterministic_fallback",
                model_identifier="deterministic-hash-256d-v1",
                provider_status="provider_unavailable",
            )
        return EmbeddingOutput(
            vector=[0.1, 0.99],
            embedding_mode="gemini_live",
            model_identifier="gemini-embedding-001",
            provider_status="live_gemini",
        )

    async def generate_detective_reply(self, *, system_instruction, grounded_context, user_message):
        return DetectiveOutput(
            reply="Reply",
            mode="deterministic_fallback",
            model_identifier="deterministic-fallback-v1",
            provider_status="deterministic_fallback",
        )


async def test_fallback_cache_never_shadows_subsequent_live_gemini_inference():
    provider = _SwitchingAIProvider()
    settings = Settings(
        app_env="test",
        gemini_api_key="test-key",
        gemini_model="gemini-2.5-flash",
        gemini_embedding_model="gemini-embedding-001",
    )
    emb_repo = InMemoryEmbeddingRepository()
    service = AIService(
        provider=provider,
        evidence_cache=InMemoryEvidenceCacheRepository(),
        embeddings=emb_repo,
        settings=settings,
    )

    # 1. While Gemini fails, returns provider_unavailable fallback (cached under fallback model id only)
    res_down = await service.analyze_evidence(
        title="Black Backpack",
        description="Lost backpack",
        category_hint="backpack",
        images=[],
    )
    assert res_down.provider_status == "provider_unavailable"
    assert res_down.analysis_mode == "deterministic_fallback"

    report = ReportRecord(
        id="rep_1",
        owner_session_id="s1",
        report_type="lost",
        title="Black Backpack",
        category="backpack",
        description="Lost backpack",
        location_text="Library",
        event_time=datetime.now(UTC),
    )
    emb_down = await service.get_or_create_report_embedding(report)
    assert emb_down.model_identifier == "deterministic-hash-256d-v1"
    report = report.model_copy(update={"embedding_id": emb_down.id})

    # 2. Once Gemini recovers, subsequent calls MUST execute live Gemini rather than returning stale fallback cache!
    provider.live_enabled = True
    res_live = await service.analyze_evidence(
        title="Black Backpack",
        description="Lost backpack",
        category_hint="backpack",
        images=[],
    )
    assert res_live.analysis_mode == "gemini_live"
    assert res_live.provider_status == "live_gemini"
    assert res_live.evidence.brand == "Peak Design"

    emb_live = await service.get_or_create_report_embedding(report)
    assert emb_live.model_identifier == "gemini-embedding-001"
    assert emb_live.embedding_mode == "gemini_live"


async def test_gemini_timeout_triggers_provider_unavailable_fallback(monkeypatch):
    settings = Settings(
        app_env="test",
        gemini_api_key="fake-key",
        ai_timeout_seconds=3,
        ai_max_retries=0,
    )
    provider = GeminiAIProvider(settings, fallback=FallbackAIProvider())

    async def _slow(*_args, **_kwargs):
        raise TimeoutError()

    monkeypatch.setattr(provider._client.aio.models, "generate_content", _slow)  # type: ignore[union-attr]
    out = await provider.extract_evidence(
        title="Lost Wallet",
        description="Brown leather wallet",
        category_hint="wallet",
        images=[],
    )
    assert out.provider_status == "provider_unavailable"
    assert out.analysis_mode == "deterministic_fallback"


async def test_malicious_user_cannot_create_lost_report_and_approve_victim_recovery():
    app = build_test_app()
    victim_finder = await open_authed_client(app)
    attacker_loser = await open_authed_client(app)
    try:
        now = datetime.now(UTC).isoformat()
        found = await victim_finder.client.post(
            "/api/v1/reports",
            json={
                "report_type": "found",
                "title": "Found Black Leather Wallet",
                "category": "wallet",
                "description": "Black leather Bellroy wallet found at station.",
                "brand": "Bellroy",
                "primary_color": "black",
                "location_text": "Metro Desk",
                "event_time": now,
                "verification_questions": [{"prompt": "What card color inside?", "expected_answer": "Blue Metro Card"}],
            },
            headers=victim_finder.csrf_headers,
        )
        assert found.status_code == 201
        q_id = found.json()["report"]["verification_questions"][0]["question_id"]

        lost = await attacker_loser.client.post(
            "/api/v1/reports",
            json={
                "report_type": "lost",
                "title": "Lost Black Leather Wallet",
                "category": "wallet",
                "description": "Black leather Bellroy wallet lost at metro station.",
                "brand": "Bellroy",
                "primary_color": "black",
                "location_text": "Metro Desk",
                "event_time": now,
            },
            headers=attacker_loser.csrf_headers,
        )
        assert lost.status_code == 201
        match_id = lost.json()["investigation"]["matches"][0]["id"]

        claim = await attacker_loser.client.post(
            "/api/v1/claims",
            json={
                "match_id": match_id,
                "claimant_note": "Trying to self-approve",
                "answers": [{"question_id": q_id, "answer": "Green Card"}],
            },
            headers=attacker_loser.csrf_headers,
        )
        assert claim.status_code == 201
        claim_id = claim.json()["id"]

        # Attacker MUST be forbidden from approving or marking recovery on victim's found item!
        r1 = await attacker_loser.client.post(
            f"/api/v1/claims/{claim_id}/review",
            json={"decision": "approve", "review_note": "Forged approval"},
            headers=attacker_loser.csrf_headers,
        )
        assert r1.status_code == 403

        r2 = await attacker_loser.client.post(
            f"/api/v1/claims/{claim_id}/recover",
            json={"handoff_note": "Forged recovery"},
            headers=attacker_loser.csrf_headers,
        )
        assert r2.status_code == 403
    finally:
        await victim_finder.client.aclose()
        await attacker_loser.client.aclose()
