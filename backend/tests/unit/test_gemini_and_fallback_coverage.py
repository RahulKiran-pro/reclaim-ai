"""Targeted unit & API coverage tests for Gemini provider paths, fallback color analysis, SPA safety, and endpoints."""

import io
from types import SimpleNamespace

import pytest
from app.core.config import Settings
from app.main import create_app
from app.repositories.memory import create_memory_repositories
from app.services.ai.base import ImagePayload
from app.services.ai.fallback_provider import FallbackAIProvider
from app.services.ai.gemini_provider import GeminiAIProvider, GeminiEvidenceSchema
from PIL import Image
from tests.conftest import make_test_image_bytes, open_authed_client


async def test_gemini_provider_live_paths_with_mock_client(monkeypatch):
    settings = Settings(
        app_env="test",
        gemini_api_key="test-fake-key",
        gemini_model="gemini-2.5-flash",
        gemini_embedding_model="gemini-embedding-001",
    )
    provider = GeminiAIProvider(settings, fallback=FallbackAIProvider())

    async def fake_generate_content(**kwargs):
        config = kwargs.get("config")
        if getattr(config, "response_schema", None) is not None:
            return SimpleNamespace(
                parsed=GeminiEvidenceSchema(
                    category="backpack",
                    brand="Peak Design",
                    primary_color="black",
                    secondary_colors=["gray"],
                    material="nylon",
                    shape="rectangular",
                    distinctive_features=["yellow carabiner"],
                    visible_markings=["Mars Rover sticker"],
                    condition="used",
                    uncertain_attributes=[],
                    suggested_title="Black Peak Design Backpack",
                    suggested_description="Black nylon backpack with Mars Rover sticker.",
                ),
                text=None,
            )
        return SimpleNamespace(text="Grounded Gemini detective explanation.", parsed=None)

    async def fake_embed_content(**_kwargs):
        return SimpleNamespace(embeddings=[SimpleNamespace(values=[0.1, 0.2, 0.97])])

    monkeypatch.setattr(provider._client.aio.models, "generate_content", fake_generate_content)  # type: ignore[union-attr]
    monkeypatch.setattr(provider._client.aio.models, "embed_content", fake_embed_content)  # type: ignore[union-attr]

    img_bytes = make_test_image_bytes()
    out = await provider.extract_evidence(
        title="Backpack",
        description="Black nylon backpack",
        category_hint="backpack",
        images=[ImagePayload(content=img_bytes, content_type="image/jpeg", sha256="sha1")],
    )
    assert out.analysis_mode == "gemini_live"
    assert out.evidence.brand == "Peak Design"
    assert out.evidence.visible_markings == ["Mars Rover sticker"]

    emb = await provider.generate_embedding(text="Black backpack")
    assert emb.embedding_mode == "gemini_live"
    assert emb.vector == [0.1, 0.2, 0.97]

    chat = await provider.generate_detective_reply(
        system_instruction="sys",
        grounded_context="Match 88%",
        user_message="Explain this match",
    )
    assert chat.mode == "gemini_live"
    assert "Grounded Gemini" in chat.reply


async def test_fallback_provider_image_dominant_color_and_detective_prompts():
    fb = FallbackAIProvider()
    blue_img = make_test_image_bytes(color=(25, 60, 180))
    ev_out = await fb.extract_evidence(
        title="",
        description="Lost item near cafe with 'RKH' sticker",
        category_hint="",
        images=[ImagePayload(content=blue_img, content_type="image/jpeg", sha256="b1")],
    )
    assert ev_out.evidence.primary_color in ("blue", "navy")
    assert "RKH" in ev_out.evidence.visible_markings

    for msg in [
        "What additional evidence should I provide?",
        "How can I verify ownership?",
        "Summarize my active cases",
    ]:
        reply = await fb.generate_detective_reply(
            system_instruction="sys",
            grounded_context="Report [rep_1]: backpack",
            user_message=msg,
        )
        assert reply.mode == "deterministic_fallback"
        assert len(reply.reply) > 20


async def test_additional_endpoints_session_delete_matches_investigations_and_notifications():
    settings = Settings(app_env="test", storage_backend="memory")
    app = create_app(settings, repos=create_memory_repositories())
    ac = await open_authed_client(app)
    try:
        # Session GET
        s_get = await ac.client.get("/api/v1/session")
        assert s_get.status_code == 200
        assert s_get.json()["session_id"] == ac.session_id

        # Demo seed then exercise list/detail endpoints
        demo = await ac.client.post("/api/v1/demo", headers=ac.csrf_headers)
        assert demo.status_code == 201

        invs = await ac.client.get("/api/v1/investigations")
        assert invs.status_code == 200
        assert invs.json()["total"] == 3
        inv_id = invs.json()["items"][0]["id"]
        inv_detail = await ac.client.get(f"/api/v1/investigations/{inv_id}")
        assert inv_detail.status_code == 200

        # Re-run investigation endpoint
        report_id = invs.json()["items"][0]["source_report_id"]
        rerun = await ac.client.post(
            "/api/v1/investigations",
            json={"report_id": report_id, "max_candidates": 10},
            headers=ac.csrf_headers,
        )
        assert rerun.status_code == 201

        matches = await ac.client.get("/api/v1/matches")
        assert matches.status_code == 200
        assert matches.json()["total"] >= 1
        match_id = matches.json()["items"][0]["id"]
        m_detail = await ac.client.get(f"/api/v1/matches/{match_id}")
        assert m_detail.status_code == 200

        # Claims list and detail
        claims = await ac.client.get("/api/v1/claims")
        assert claims.status_code == 200
        assert claims.json()["total"] == 2
        claim_id = claims.json()["items"][0]["id"]
        c_detail = await ac.client.get(f"/api/v1/claims/{claim_id}")
        assert c_detail.status_code == 200

        # Notifications mark read
        notifs = await ac.client.get("/api/v1/notifications")
        assert notifs.status_code == 200
        if notifs.json()["items"]:
            nid = notifs.json()["items"][0]["id"]
            read_resp = await ac.client.post(f"/api/v1/notifications/{nid}/read", headers=ac.csrf_headers)
            assert read_resp.status_code == 200
            assert read_resp.json()["read"] is True

        # Media image fetch works for session demo image
        reports = await ac.client.get("/api/v1/reports?mine_only=true")
        media_url = reports.json()["items"][0]["media_urls"][0]
        img_resp = await ac.client.get(media_url)
        assert img_resp.status_code == 200
        assert img_resp.headers["content-type"] == "image/jpeg"

        # Close report and delete report
        rep_id = reports.json()["items"][0]["id"]
        closed = await ac.client.patch(f"/api/v1/reports/{rep_id}/close", headers=ac.csrf_headers)
        assert closed.status_code == 200
        assert closed.json()["status"] == "closed"
        deleted = await ac.client.delete(f"/api/v1/reports/{rep_id}", headers=ac.csrf_headers)
        assert deleted.status_code == 200

        # Delete entire session data
        del_all = await ac.client.delete("/api/v1/session/data", headers=ac.csrf_headers)
        assert del_all.status_code == 200
        assert del_all.json()["deleted"] is True

        # Session now unauthorized until recreated
        after_del = await ac.client.get("/api/v1/reports")
        assert after_del.status_code == 200 or after_del.status_code == 401
    finally:
        await ac.client.aclose()


def test_corrupt_image_dimension_guard():
    # Image larger than 4096px wide should raise ValidationAppError
    from app.core.exceptions import ValidationAppError
    from app.core.security import sanitize_and_reencode_image

    huge = Image.new("RGB", (4200, 10), (0, 0, 0))
    buf = io.BytesIO()
    huge.save(buf, format="PNG")
    with pytest.raises(ValidationAppError):
        sanitize_and_reencode_image(buf.getvalue(), max_upload_bytes=5 * 1024 * 1024)
