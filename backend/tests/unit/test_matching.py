"""Unit tests for hybrid matching engine components, weights, contradictions, and coverage."""

from datetime import UTC, datetime, timedelta

import pytest
from app.core.config import Settings
from app.models.domain import ReportRecord
from app.services.matching.explainer import build_grounded_explanation
from app.services.matching.scorer import cosine_similarity, evaluate_match, haversine_km


def _report(**overrides) -> ReportRecord:
    now = datetime(2026, 12, 10, 10, 0, tzinfo=UTC)
    defaults = {
        "id": "rep_default",
        "owner_session_id": "sess_1",
        "report_type": "lost",
        "title": "Black Backpack",
        "category": "backpack",
        "description": "Black nylon commuter backpack with Mars Rover sticker.",
        "brand": "Peak Design",
        "primary_color": "black",
        "secondary_colors": ["gray"],
        "material": "nylon",
        "shape": "rectangular",
        "distinctive_features": ["yellow carabiner on strap"],
        "visible_markings": ["Mars Rover sticker"],
        "condition": "used",
        "location_text": "Central Library",
        "latitude": 12.9716,
        "longitude": 77.5946,
        "event_time": now - timedelta(hours=10),
    }
    defaults.update(overrides)
    return ReportRecord(**defaults)


def test_cosine_similarity_handles_edge_cases():
    assert cosine_similarity([1.0, 0.0, 0.0], [1.0, 0.0, 0.0]) == 1.0
    assert cosine_similarity([1.0, 0.0], [0.0, 1.0]) == 0.0
    assert cosine_similarity([0.0, 0.0], [1.0, 0.0]) is None
    assert cosine_similarity([1.0, 0.0], [1.0, 0.0, 0.0]) is None
    assert cosine_similarity(None, [1.0, 0.0]) is None
    assert cosine_similarity([float("nan"), 1.0], [1.0, 1.0]) is None


def test_haversine_distance_accuracy():
    assert haversine_km(12.9716, 77.5946, 12.9716, 77.5946) == 0.0
    dist = haversine_km(12.9716, 77.5946, 16.5062, 80.6480)
    assert 490.0 < dist < 530.0


def test_settings_validate_weights_and_production_guards():
    with pytest.raises(ValueError, match=r"sum to 1\.0"):
        Settings(weight_semantic=0.9, weight_visual=0.3)

    with pytest.raises(ValueError, match="STORAGE_BACKEND=firestore"):
        Settings(app_env="production", storage_backend="memory")

    with pytest.raises(ValueError, match="SESSION_SECRET"):
        Settings(
            app_env="production",
            storage_backend="firestore",
            google_cloud_project="proj",
            session_secret="short",
        )


def test_matching_weights_and_strong_match():
    settings = Settings(app_env="test")
    lost = _report(id="lost_1", report_type="lost")
    found = _report(
        id="found_1",
        report_type="found",
        owner_session_id="sess_2",
        latitude=12.9720,
        longitude=77.5950,
        event_time=lost.event_time + timedelta(hours=3),
    )
    vec = [0.6, 0.8, 0.0]
    res = evaluate_match(
        lost=lost,
        found=found,
        lost_embedding=vec,
        found_embedding=vec,
        settings=settings,
    )
    assert res.overall_score >= 0.88
    assert res.evidence_coverage >= 0.90
    assert res.semantic_score == 1.0
    assert res.visual_score == 1.0
    assert res.geographical_score is not None and res.geographical_score >= 0.95
    assert res.temporal_score == 1.0
    assert res.distinctive_score == 1.0
    assert not res.contradictory_evidence

    explanation, action, mode = build_grounded_explanation(lost=lost, found=found, evaluation=res)
    assert "backpack" in explanation.lower()
    assert "verified" in explanation.lower()
    assert mode == "deterministic_fallback"
    assert action


def test_missing_evidence_not_treated_as_match_and_dampened():
    settings = Settings(app_env="test")
    sparse_lost = _report(
        id="lost_sparse",
        brand=None,
        primary_color=None,
        material=None,
        shape=None,
        condition=None,
        distinctive_features=[],
        visible_markings=[],
        latitude=None,
        longitude=None,
    )
    sparse_found = _report(
        id="found_sparse",
        report_type="found",
        brand=None,
        primary_color=None,
        material=None,
        shape=None,
        condition=None,
        distinctive_features=[],
        visible_markings=[],
        latitude=None,
        longitude=None,
        event_time=sparse_lost.event_time + timedelta(hours=2),
    )
    res = evaluate_match(
        lost=sparse_lost,
        found=sparse_found,
        lost_embedding=[1.0, 0.0],
        found_embedding=[1.0, 0.0],
        settings=settings,
    )
    assert res.evidence_coverage < 0.65
    assert res.overall_score < 0.85
    assert res.distinctive_score is None
    assert len(res.missing_information) >= 3


def test_contradiction_penalties_for_brand_category_timeline_and_distance():
    settings = Settings(app_env="test")
    lost = _report(id="lost_a")
    contradictory = _report(
        id="found_b",
        report_type="found",
        category="earbuds",
        brand="Sony",
        primary_color="silver",
        material="plastic",
        distinctive_features=["cracked hinge"],
        visible_markings=["ZZ"],
        latitude=16.5062,
        longitude=80.6480,
        event_time=lost.event_time - timedelta(hours=12),  # impossible timeline!
    )
    res = evaluate_match(
        lost=lost,
        found=contradictory,
        lost_embedding=[1.0, 0.0],
        found_embedding=[0.2, 0.98],
        settings=settings,
    )
    types_found = {c.contradiction_type for c in res.contradictory_evidence}
    assert "incompatible_category" in types_found
    assert "conflicting_brand" in types_found
    assert "impossible_timeline" in types_found
    assert "incompatible_location" in types_found
    assert res.overall_score < 0.25

    explanation, _, _ = build_grounded_explanation(lost=lost, found=contradictory, evaluation=res)
    assert "contradictions" in explanation.lower() or "conflicting" in explanation.lower()


def test_location_text_fallback_when_coordinates_missing():
    settings = Settings(app_env="test")
    lost = _report(latitude=None, longitude=None, location_text="Indiranagar Metro Platform B")
    found = _report(
        report_type="found",
        latitude=None,
        longitude=None,
        location_text="Indiranagar Metro Lost Desk",
        event_time=lost.event_time + timedelta(hours=1),
    )
    res = evaluate_match(
        lost=lost,
        found=found,
        lost_embedding=[1.0, 0.0],
        found_embedding=[1.0, 0.0],
        settings=settings,
    )
    assert res.distance_km is None
    assert res.geographical_score is not None and res.geographical_score > 0.3
