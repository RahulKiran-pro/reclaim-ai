"""Labeled synthetic matching evaluation suite measuring Precision@1, Recall@3, and MRR."""

from datetime import UTC, datetime, timedelta

from app.core.config import Settings
from app.models.domain import ReportRecord
from app.services.ai.fallback_provider import FallbackAIProvider
from app.services.matching.scorer import evaluate_match


def _make_report(
    rid: str,
    *,
    report_type: str,
    title: str,
    category: str,
    description: str,
    brand: str | None = None,
    primary_color: str | None = None,
    material: str | None = None,
    shape: str | None = None,
    distinctive: list[str] | None = None,
    markings: list[str] | None = None,
    location: str = "Central Campus",
    lat: float | None = 12.9716,
    lon: float | None = 77.5946,
    event_time: datetime,
) -> ReportRecord:
    return ReportRecord(
        id=rid,
        owner_session_id=f"sess_{report_type}",
        report_type=report_type,  # type: ignore[arg-type]
        title=title,
        category=category,
        description=description,
        brand=brand,
        primary_color=primary_color,
        material=material,
        shape=shape,
        distinctive_features=distinctive or [],
        visible_markings=markings or [],
        condition="used",
        location_text=location,
        latitude=lat,
        longitude=lon,
        event_time=event_time,
    )


async def test_synthetic_matching_ranking_metrics_precision_recall_mrr():
    """Verify ranking metrics across true matches, lookalikes, wrong brands, bad timelines, and sparse items."""
    settings = Settings(app_env="test")
    fb = FallbackAIProvider()
    now = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)

    # 5 distinct lost queries, each paired against 5 candidates (1 true match + 4 hard distractors)
    cases: list[tuple[ReportRecord, list[ReportRecord], str]] = [
        (
            _make_report(
                "q1_lost",
                report_type="lost",
                title="Black Peak Design Everyday Backpack",
                category="backpack",
                description="Black nylon Peak Design backpack with yellow carabiner and Mars Rover sticker.",
                brand="Peak Design",
                primary_color="black",
                material="nylon",
                shape="rectangular",
                distinctive=["yellow carabiner"],
                markings=["Mars Rover sticker"],
                event_time=now - timedelta(hours=10),
            ),
            [
                _make_report(
                    "q1_true",
                    report_type="found",
                    title="Found Black Nylon Peak Design Bag",
                    category="backpack",
                    description="Black nylon backpack with yellow carabiner and Mars Rover sticker found at desk.",
                    brand="Peak Design",
                    primary_color="black",
                    material="nylon",
                    shape="rectangular",
                    distinctive=["yellow carabiner"],
                    markings=["Mars Rover sticker"],
                    lat=12.9720,
                    lon=77.5950,
                    event_time=now - timedelta(hours=6),
                ),
                _make_report(
                    "q1_wrong_brand",
                    report_type="found",
                    title="Found Black Herschel Backpack",
                    category="backpack",
                    description="Black canvas Herschel backpack with white patch.",
                    brand="Herschel",
                    primary_color="black",
                    material="canvas",
                    shape="rectangular",
                    distinctive=["red pin"],
                    event_time=now - timedelta(hours=6),
                ),
                _make_report(
                    "q1_impossible_time",
                    report_type="found",
                    title="Found Black Peak Design Backpack",
                    category="backpack",
                    description="Black nylon Peak Design backpack found yesterday.",
                    brand="Peak Design",
                    primary_color="black",
                    material="nylon",
                    event_time=now - timedelta(hours=30),  # 20h BEFORE lost!
                ),
                _make_report(
                    "q1_far_location",
                    report_type="found",
                    title="Found Black Peak Design Backpack",
                    category="backpack",
                    description="Black nylon Peak Design backpack turned in at Harbor Station.",
                    brand="Peak Design",
                    primary_color="black",
                    material="nylon",
                    lat=16.5062,
                    lon=80.6480,  # >500 km away!
                    event_time=now - timedelta(hours=5),
                ),
                _make_report(
                    "q1_sparse",
                    report_type="found",
                    title="Found Bag",
                    category="backpack",
                    description="Found a bag in campus area.",
                    lat=None,
                    lon=None,
                    event_time=now - timedelta(hours=5),
                ),
            ],
            "q1_true",
        ),
        (
            _make_report(
                "q2_lost",
                report_type="lost",
                title="Silver Sony WF-1000XM5 Earbuds",
                category="earbuds",
                description="Silver oval Sony charging case with initials RK engraved inside lid.",
                brand="Sony",
                primary_color="silver",
                material="plastic",
                shape="oval",
                distinctive=["scuff on hinge"],
                markings=["RK engraved"],
                event_time=now - timedelta(hours=12),
            ),
            [
                _make_report(
                    "q2_lookalike",
                    report_type="found",
                    title="Found Silver Apple AirPods Case",
                    category="earbuds",
                    description="White/silver Apple AirPods charging case found near metro.",
                    brand="Apple",
                    primary_color="white",
                    material="plastic",
                    shape="oval",
                    event_time=now - timedelta(hours=8),
                ),
                _make_report(
                    "q2_true",
                    report_type="found",
                    title="Found Silver Sony Earbuds Case",
                    category="earbuds",
                    description="Silver oval Sony charging case with RK engraved inside lid and hinge scuff.",
                    brand="Sony",
                    primary_color="silver",
                    material="plastic",
                    shape="oval",
                    distinctive=["scuff near hinge"],
                    markings=["RK engraved"],
                    lat=12.9722,
                    lon=77.5949,
                    event_time=now - timedelta(hours=9),
                ),
                _make_report(
                    "q2_wrong_cat",
                    report_type="found",
                    title="Found Silver Sony Watch",
                    category="watch",
                    description="Silver Sony smartwatch.",
                    brand="Sony",
                    primary_color="silver",
                    event_time=now - timedelta(hours=8),
                ),
            ],
            "q2_true",
        ),
        (
            _make_report(
                "q3_lost",
                report_type="lost",
                title="Brown Bellroy Leather Wallet",
                category="wallet",
                description="Slim brown leather Bellroy bifold wallet with golden owl stamp.",
                brand="Bellroy",
                primary_color="brown",
                material="leather",
                shape="slim",
                markings=["golden owl stamp"],
                event_time=now - timedelta(days=2),
            ),
            [
                _make_report(
                    "q3_true",
                    report_type="found",
                    title="Found Brown Leather Wallet",
                    category="wallet",
                    description="Brown leather Bellroy slim wallet with owl embossing.",
                    brand="Bellroy",
                    primary_color="brown",
                    material="leather",
                    shape="slim",
                    markings=["owl stamp"],
                    event_time=now - timedelta(days=1),
                ),
                _make_report(
                    "q3_diff_color",
                    report_type="found",
                    title="Found Black Leather Wallet",
                    category="wallet",
                    description="Black leather Fossil wallet with zipper.",
                    brand="Fossil",
                    primary_color="black",
                    material="leather",
                    event_time=now - timedelta(days=1),
                ),
            ],
            "q3_true",
        ),
        (
            _make_report(
                "q4_lost",
                report_type="lost",
                title="Teal Hydro Flask 32oz Bottle",
                category="water_bottle",
                description="Teal stainless steel cylindrical Hydro Flask with Summit Trail sticker.",
                brand="Hydro Flask",
                primary_color="teal",
                material="stainless steel",
                shape="cylindrical",
                markings=["Summit Trail sticker"],
                event_time=now - timedelta(hours=20),
            ),
            [
                _make_report(
                    "q4_wrong_time",
                    report_type="found",
                    title="Found Teal Hydro Flask",
                    category="water_bottle",
                    description="Teal Hydro Flask bottle.",
                    brand="Hydro Flask",
                    primary_color="teal",
                    event_time=now - timedelta(hours=40),  # Found before lost
                ),
                _make_report(
                    "q4_true",
                    report_type="found",
                    title="Found Teal Insulated Bottle",
                    category="water_bottle",
                    description="Teal stainless steel cylindrical Hydro Flask with Summit Trail decal.",
                    brand="Hydro Flask",
                    primary_color="teal",
                    material="stainless steel",
                    shape="cylindrical",
                    markings=["Summit Trail decal"],
                    event_time=now - timedelta(hours=12),
                ),
            ],
            "q4_true",
        ),
    ]

    hits_at_1 = 0
    hits_at_3 = 0
    reciprocal_ranks: list[float] = []

    for query, candidates, expected_id in cases:
        q_emb = await fb.generate_embedding(text=f"{query.title} {query.description}")
        scored = []
        for cand in candidates:
            c_emb = await fb.generate_embedding(text=f"{cand.title} {cand.description}")
            ev = evaluate_match(
                lost=query,
                found=cand,
                lost_embedding=q_emb.vector,
                found_embedding=c_emb.vector,
                lost_embedding_model=q_emb.model_identifier,
                found_embedding_model=c_emb.model_identifier,
                settings=settings,
            )
            scored.append((cand.id, ev.overall_score))
        scored.sort(key=lambda x: x[1], reverse=True)
        ranked_ids = [cid for cid, _ in scored]
        rank = ranked_ids.index(expected_id) + 1
        if rank == 1:
            hits_at_1 += 1
        if rank <= 3:
            hits_at_3 += 1
        reciprocal_ranks.append(1.0 / rank)

    precision_at_1 = hits_at_1 / len(cases)
    recall_at_3 = hits_at_3 / len(cases)
    mrr = sum(reciprocal_ranks) / len(cases)

    assert precision_at_1 == 1.0
    assert recall_at_3 == 1.0
    assert mrr == 1.0


def test_cross_model_embeddings_never_compared():
    settings = Settings(app_env="test")
    now = datetime.now(UTC)
    lost = _make_report(
        "l1",
        report_type="lost",
        title="Black Bag",
        category="backpack",
        description="Black nylon bag.",
        event_time=now - timedelta(hours=4),
    )
    found = _make_report(
        "f1",
        report_type="found",
        title="Black Bag",
        category="backpack",
        description="Black nylon bag.",
        event_time=now - timedelta(hours=1),
    )
    # Same vector dimensions, DIFFERENT model identifiers -> semantic score MUST be None!
    res = evaluate_match(
        lost=lost,
        found=found,
        lost_embedding=[1.0, 0.0, 0.0],
        found_embedding=[1.0, 0.0, 0.0],
        lost_embedding_model="deterministic-hash-256d-v1",
        found_embedding_model="gemini-embedding-001",
        settings=settings,
    )
    assert res.semantic_score is None
    assert any("mismatch" in m.lower() for m in res.missing_information)
