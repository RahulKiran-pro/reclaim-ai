"""Integration tests for full REST API workflow: report -> investigate -> match -> claim -> review -> recover."""

from datetime import UTC, datetime, timedelta

from tests.conftest import build_test_app, make_test_image_bytes, open_authed_client


async def test_health_and_readiness(authed_client):
    h = await authed_client.client.get("/health")
    assert h.status_code == 200
    assert h.json()["status"] == "ok"

    r = await authed_client.client.get("/ready")
    assert r.status_code == 200
    assert r.json()["storage_backend"] == "memory"


async def test_full_two_session_investigation_and_recovery_lifecycle():
    app = build_test_app()
    loser = await open_authed_client(app)
    finder = await open_authed_client(app)
    try:
        # 1. Finder uploads sanitized photograph and submits Found report with verification question
        img = make_test_image_bytes(fmt="PNG", color=(20, 22, 30))
        up = await finder.client.post(
            "/api/v1/media",
            files={"file": ("backpack.png", img, "image/png")},
            headers=finder.csrf_headers,
        )
        assert up.status_code == 201
        media_id = up.json()["media_id"]

        now = datetime.now(UTC)
        found_resp = await finder.client.post(
            "/api/v1/reports",
            json={
                "report_type": "found",
                "title": "Found Black Peak Design Backpack",
                "category": "backpack",
                "description": "Black nylon Peak Design backpack found in Central Library with Mars Rover sticker.",
                "brand": "Peak Design",
                "primary_color": "black",
                "material": "nylon",
                "shape": "rectangular",
                "distinctive_features": ["yellow carabiner on strap"],
                "visible_markings": ["Mars Rover sticker"],
                "condition": "used",
                "location_text": "Central Library Desk",
                "latitude": 12.9718,
                "longitude": 77.5948,
                "event_time": (now - timedelta(hours=2)).isoformat(),
                "media_ids": [media_id],
                "confidential_details": "Finder holds item at Security Desk #2",
                "verification_questions": [
                    {
                        "prompt": "What sticker is inside the front laptop sleeve?",
                        "expected_answer": "Mars Rover",
                    }
                ],
                "auto_investigate": True,
            },
            headers=finder.csrf_headers,
        )
        assert found_resp.status_code == 201
        found_id = found_resp.json()["report"]["id"]

        # 2. Loser runs /analysis preview, then submits Lost report triggering automatic investigation
        analysis_resp = await loser.client.post(
            "/api/v1/analysis",
            data={
                "title": "Lost Black Backpack",
                "description": "Black nylon Peak Design backpack lost near Central Library reading hall.",
                "category_hint": "backpack",
            },
            headers=loser.csrf_headers,
        )
        assert analysis_resp.status_code == 200
        assert analysis_resp.json()["evidence"]["category"] == "backpack"

        lost_resp = await loser.client.post(
            "/api/v1/reports",
            json={
                "report_type": "lost",
                "title": "Lost Black Peak Design Commuter Backpack",
                "category": "backpack",
                "description": "Black nylon Peak Design backpack with yellow carabiner and Mars Rover sticker.",
                "brand": "Peak Design",
                "primary_color": "black",
                "material": "nylon",
                "shape": "rectangular",
                "distinctive_features": ["yellow carabiner"],
                "visible_markings": ["Mars Rover sticker"],
                "condition": "used",
                "location_text": "Central Library 2nd Floor",
                "latitude": 12.9716,
                "longitude": 77.5946,
                "event_time": (now - timedelta(hours=6)).isoformat(),
                "confidential_details": "My student card inside secret pocket",
                "auto_investigate": True,
            },
            headers=loser.csrf_headers,
        )
        assert lost_resp.status_code == 201
        body = lost_resp.json()
        inv = body["investigation"]
        assert inv["status"] == "completed"
        assert len(inv["steps"]) == 5
        assert inv["matches_found"] >= 1
        match = inv["matches"][0]
        assert match["found_report_id"] == found_id
        assert match["overall_score"] >= 0.70

        # Ensure finder verification question prompt is shown, but NEVER answer/hash
        q_prompt = match["found_report"]["verification_questions"][0]
        assert "expected_answer" not in q_prompt
        assert "answer_hash" not in q_prompt

        # 3. Loser submits ownership claim with correct verification answer
        claim_resp = await loser.client.post(
            "/api/v1/claims",
            json={
                "match_id": match["id"],
                "claimant_note": "I lost this near 2nd floor study carrels.",
                "answers": [
                    {
                        "question_id": q_prompt["question_id"],
                        "answer": "  mars   rover ",
                    }
                ],
            },
            headers=loser.csrf_headers,
        )
        assert claim_resp.status_code == 201
        claim = claim_resp.json()
        assert claim["automated_verification_passed"] is True
        assert claim["status"] == "under_review"  # Never auto-transferred!

        # 4. Authorized finder reviews & approves, then confirms recovery
        approve_resp = await finder.client.post(
            f"/api/v1/claims/{claim['id']}/review",
            json={"decision": "approve", "review_note": "Verified sticker matches."},
            headers=finder.csrf_headers,
        )
        assert approve_resp.status_code == 200
        assert approve_resp.json()["status"] == "approved"

        recover_resp = await finder.client.post(
            f"/api/v1/claims/{claim['id']}/recover",
            json={"handoff_note": "Handed over at Library Desk."},
            headers=finder.csrf_headers,
        )
        assert recover_resp.status_code == 200
        assert recover_resp.json()["status"] == "recovered"

        # 5. Dashboard & notifications reflect real state
        dash = await loser.client.get("/api/v1/dashboard")
        assert dash.status_code == 200
        assert dash.json()["stats"]["recovered_items_count"] == 1

        # 6. Reclaim Detective summarizes authorized match
        chat = await loser.client.post(
            "/api/v1/detective/chat",
            json={"message": "Why is this item a potential match?", "match_id": match["id"]},
            headers=loser.csrf_headers,
        )
        assert chat.status_code == 200
        assert "reply" in chat.json()
    finally:
        await loser.client.aclose()
        await finder.client.aclose()


async def test_demo_endpoint_seeds_six_scenarios_with_real_scores(authed_client):
    resp = await authed_client.client.post("/api/v1/demo", headers=authed_client.csrf_headers)
    assert resp.status_code == 201
    data = resp.json()
    assert data["initialized"] is True
    assert data["reports_created"] == 8
    assert data["investigations_executed"] == 3
    assert data["matches_computed"] >= 3
    assert len(data["scenario_summary"]) == 6

    # Verify matched backpack outscores contradictory backpack and incompatible candidate
    s1 = data["scenario_summary"][0]["computed_score"]
    s2 = data["scenario_summary"][1]["computed_score"]
    s4 = data["scenario_summary"][3]["computed_score"]
    assert s1 is not None and s2 is not None and s4 is not None
    assert s1 > s2 > s4

    dash = await authed_client.client.get("/api/v1/dashboard")
    assert dash.status_code == 200
    assert dash.json()["stats"]["recovered_items_count"] == 1
