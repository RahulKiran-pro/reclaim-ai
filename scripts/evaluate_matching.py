"""Run labeled synthetic matching evaluation and print Precision@1, Recall@3, and MRR.

Note: Synthetic benchmark metrics evaluate ranking logic under controlled conditions and
must not be interpreted as real-world recovery accuracy.
"""

import asyncio
from datetime import UTC, datetime, timedelta

from app.core.config import Settings
from app.models.domain import ReportRecord
from app.services.ai.fallback_provider import FallbackAIProvider
from app.services.matching.scorer import evaluate_match


def _r(
    rid: str,
    *,
    rt: str,
    title: str,
    cat: str,
    desc: str,
    brand: str | None = None,
    color: str | None = None,
    mat: str | None = None,
    shape: str | None = None,
    distinctive: list[str] | None = None,
    markings: list[str] | None = None,
    lat: float | None = 12.9716,
    lon: float | None = 77.5946,
    dt: datetime,
) -> ReportRecord:
    return ReportRecord(
        id=rid,
        owner_session_id=f"s_{rt}",
        report_type=rt,  # type: ignore[arg-type]
        title=title,
        category=cat,
        description=desc,
        brand=brand,
        primary_color=color,
        material=mat,
        shape=shape,
        distinctive_features=distinctive or [],
        visible_markings=markings or [],
        condition="used",
        location_text="Campus Zone",
        latitude=lat,
        longitude=lon,
        event_time=dt,
    )


async def main() -> None:
    settings = Settings(app_env="test")
    fb = FallbackAIProvider()
    now = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)

    cases = [
        (
            "Peak Design Backpack",
            _r(
                "q1",
                rt="lost",
                title="Black Peak Design Everyday Backpack",
                cat="backpack",
                desc="Black nylon Peak Design backpack with yellow carabiner and Mars Rover sticker.",
                brand="Peak Design",
                color="black",
                mat="nylon",
                shape="rectangular",
                distinctive=["yellow carabiner"],
                markings=["Mars Rover sticker"],
                dt=now - timedelta(hours=10),
            ),
            [
                _r(
                    "q1_true",
                    rt="found",
                    title="Found Black Nylon Peak Design Bag",
                    cat="backpack",
                    desc="Black nylon backpack with yellow carabiner and Mars Rover sticker.",
                    brand="Peak Design",
                    color="black",
                    mat="nylon",
                    shape="rectangular",
                    distinctive=["yellow carabiner"],
                    markings=["Mars Rover sticker"],
                    lat=12.9720,
                    lon=77.5950,
                    dt=now - timedelta(hours=6),
                ),
                _r(
                    "q1_wrong_brand",
                    rt="found",
                    title="Found Black Herschel Backpack",
                    cat="backpack",
                    desc="Black canvas Herschel backpack with white patch.",
                    brand="Herschel",
                    color="black",
                    mat="canvas",
                    shape="rectangular",
                    distinctive=["red pin"],
                    dt=now - timedelta(hours=6),
                ),
                _r(
                    "q1_impossible_time",
                    rt="found",
                    title="Found Black Peak Design Backpack",
                    cat="backpack",
                    desc="Black nylon Peak Design backpack found earlier.",
                    brand="Peak Design",
                    color="black",
                    mat="nylon",
                    dt=now - timedelta(hours=30),
                ),
                _r(
                    "q1_far_loc",
                    rt="found",
                    title="Found Black Peak Design Backpack",
                    cat="backpack",
                    desc="Black nylon Peak Design backpack turned in at Harbor Terminal.",
                    brand="Peak Design",
                    color="black",
                    mat="nylon",
                    lat=16.5062,
                    lon=80.6480,
                    dt=now - timedelta(hours=5),
                ),
                _r(
                    "q1_sparse",
                    rt="found",
                    title="Found Bag",
                    cat="backpack",
                    desc="Found a bag in campus area.",
                    lat=None,
                    lon=None,
                    dt=now - timedelta(hours=5),
                ),
            ],
            "q1_true",
        ),
        (
            "Sony Silver Earbuds",
            _r(
                "q2",
                rt="lost",
                title="Silver Sony WF-1000XM5 Wireless Earbuds",
                cat="earbuds",
                desc="Silver oval Sony charging case with initials RK engraved inside lid.",
                brand="Sony",
                color="silver",
                mat="plastic",
                shape="oval",
                distinctive=["scuff on hinge"],
                markings=["RK engraved"],
                dt=now - timedelta(hours=12),
            ),
            [
                _r(
                    "q2_lookalike",
                    rt="found",
                    title="Found Silver Apple AirPods Case",
                    cat="earbuds",
                    desc="White/silver Apple AirPods charging case found near metro.",
                    brand="Apple",
                    color="white",
                    mat="plastic",
                    shape="oval",
                    dt=now - timedelta(hours=8),
                ),
                _r(
                    "q2_true",
                    rt="found",
                    title="Found Silver Sony Earbuds Case",
                    cat="earbuds",
                    desc="Silver oval Sony charging case with RK engraved inside lid and hinge scuff.",
                    brand="Sony",
                    color="silver",
                    mat="plastic",
                    shape="oval",
                    distinctive=["scuff near hinge"],
                    markings=["RK engraved"],
                    lat=12.9722,
                    lon=77.5949,
                    dt=now - timedelta(hours=9),
                ),
                _r(
                    "q2_wrong_cat",
                    rt="found",
                    title="Found Silver Sony Watch",
                    cat="watch",
                    desc="Silver Sony smartwatch.",
                    brand="Sony",
                    color="silver",
                    dt=now - timedelta(hours=8),
                ),
            ],
            "q2_true",
        ),
        (
            "Bellroy Leather Wallet",
            _r(
                "q3",
                rt="lost",
                title="Brown Bellroy Leather Wallet",
                cat="wallet",
                desc="Slim brown leather Bellroy bifold wallet with golden owl stamp.",
                brand="Bellroy",
                color="brown",
                mat="leather",
                shape="slim",
                markings=["golden owl stamp"],
                dt=now - timedelta(days=2),
            ),
            [
                _r(
                    "q3_true",
                    rt="found",
                    title="Found Brown Leather Wallet",
                    cat="wallet",
                    desc="Brown leather Bellroy slim wallet with owl embossing.",
                    brand="Bellroy",
                    color="brown",
                    mat="leather",
                    shape="slim",
                    markings=["owl stamp"],
                    dt=now - timedelta(days=1),
                ),
                _r(
                    "q3_diff_color",
                    rt="found",
                    title="Found Black Leather Wallet",
                    cat="wallet",
                    desc="Black leather Fossil wallet with zipper.",
                    brand="Fossil",
                    color="black",
                    mat="leather",
                    dt=now - timedelta(days=1),
                ),
            ],
            "q3_true",
        ),
        (
            "Hydro Flask Bottle",
            _r(
                "q4",
                rt="lost",
                title="Teal Hydro Flask 32oz Bottle",
                cat="water_bottle",
                desc="Teal stainless steel cylindrical Hydro Flask with Summit Trail sticker.",
                brand="Hydro Flask",
                color="teal",
                mat="stainless steel",
                shape="cylindrical",
                markings=["Summit Trail sticker"],
                dt=now - timedelta(hours=20),
            ),
            [
                _r(
                    "q4_wrong_time",
                    rt="found",
                    title="Found Teal Hydro Flask",
                    cat="water_bottle",
                    desc="Teal Hydro Flask bottle.",
                    brand="Hydro Flask",
                    color="teal",
                    dt=now - timedelta(hours=40),
                ),
                _r(
                    "q4_true",
                    rt="found",
                    title="Found Teal Insulated Bottle",
                    cat="water_bottle",
                    desc="Teal stainless steel cylindrical Hydro Flask with Summit Trail decal.",
                    brand="Hydro Flask",
                    color="teal",
                    mat="stainless steel",
                    shape="cylindrical",
                    markings=["Summit Trail decal"],
                    dt=now - timedelta(hours=12),
                ),
            ],
            "q4_true",
        ),
    ]

    p1 = 0
    r3 = 0
    rrs: list[float] = []
    for label, query, cands, expected_id in cases:
        q_emb = await fb.generate_embedding(text=f"{query.title} {query.description}")
        scored = []
        for c in cands:
            c_emb = await fb.generate_embedding(text=f"{c.title} {c.description}")
            ev = evaluate_match(
                lost=query,
                found=c,
                lost_embedding=q_emb.vector,
                found_embedding=c_emb.vector,
                lost_embedding_model=q_emb.model_identifier,
                found_embedding_model=c_emb.model_identifier,
                settings=settings,
            )
            scored.append((c.id, ev.overall_score, ev.evidence_coverage, len(ev.contradictory_evidence)))
        scored.sort(key=lambda x: x[1], reverse=True)
        rank = [x[0] for x in scored].index(expected_id) + 1
        if rank == 1:
            p1 += 1
        if rank <= 3:
            r3 += 1
        rrs.append(1.0 / rank)
        print(f"[{label}] rank={rank} | top={scored[0][0]} ({scored[0][1]:.3f}) | runner_up={scored[1][0]} ({scored[1][1]:.3f})")

    n = len(cases)
    print(f"Precision@1: {p1 / n:.2f} | Recall@3: {r3 / n:.2f} | MRR: {sum(rrs) / n:.2f} (n={n} synthetic queries)")


if __name__ == "__main__":
    asyncio.run(main())
