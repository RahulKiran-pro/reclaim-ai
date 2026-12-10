"""Extended performance benchmark across 40, 100, and 500 candidates + FastAPI API latency."""

import asyncio
import statistics
import time
from datetime import UTC, datetime, timedelta

from httpx import ASGITransport, AsyncClient

from app.core.config import Settings
from app.main import create_app
from app.models.domain import ReportRecord
from app.repositories.memory import create_memory_repositories
from app.services.ai.fallback_provider import FallbackAIProvider
from app.services.ai.service import AIService
from app.services.investigation.orchestrator import InvestigationOrchestrator
from app.services.matching.scorer import evaluate_match
from app.services.notifications.notification_service import NotificationService


async def benchmark_candidate_scale(n_candidates: int) -> dict[str, float]:
    settings = Settings(app_env="test", storage_backend="memory", max_candidates_to_retrieve=200)
    repos = create_memory_repositories()
    ai = AIService(
        provider=FallbackAIProvider(),
        evidence_cache=repos.evidence_cache,
        embeddings=repos.embeddings,
        settings=settings,
    )
    notifs = NotificationService(repos.notifications, repos.audit_events)
    orchestrator = InvestigationOrchestrator(
        repos=repos, ai_service=ai, notifications=notifs, settings=settings
    )

    now = datetime.now(UTC)
    for i in range(n_candidates):
        await repos.reports.create(
            ReportRecord(
                id=f"rep_scale_found_{n_candidates}_{i}",
                owner_session_id="sess_scale_finder",
                report_type="found",
                title=f"Found Backpack #{i}",
                category="backpack" if i % 5 != 0 else "wallet",
                description=f"Black nylon backpack #{i} near library wing.",
                brand="Peak Design" if i % 4 == 0 else "Herschel",
                primary_color="black" if i % 2 == 0 else "navy",
                material="nylon",
                shape="rectangular",
                distinctive_features=["yellow carabiner"] if i == 0 else ["plain strap"],
                visible_markings=["Mars Rover sticker"] if i == 0 else [],
                condition="used",
                location_text="Central Library",
                latitude=12.9716 + (i * 0.0005),
                longitude=77.5946 + (i * 0.0005),
                event_time=now - timedelta(hours=1),
            )
        )

    lost = ReportRecord(
        id=f"rep_scale_lost_{n_candidates}",
        owner_session_id="sess_scale_loser",
        report_type="lost",
        title="Black Peak Design Commuter Backpack",
        category="backpack",
        description="Black nylon Peak Design backpack with yellow carabiner and Mars Rover sticker.",
        brand="Peak Design",
        primary_color="black",
        material="nylon",
        shape="rectangular",
        distinctive_features=["yellow carabiner"],
        visible_markings=["Mars Rover sticker"],
        condition="used",
        location_text="Central Library 2nd Floor",
        latitude=12.9716,
        longitude=77.5946,
        event_time=now - timedelta(hours=6),
    )
    await repos.reports.create(lost)

    # Bounded retrieval cap stays fixed at 40 regardless of DB size (500 stays bounded!)
    inv_cold, _ = await orchestrator.run_investigation(report_id=lost.id, max_candidates=40)
    inv_warm, _ = await orchestrator.run_investigation(report_id=lost.id, max_candidates=40)

    # Also measure raw pairwise scoring across all n_candidates directly
    vec = [0.5] * 256
    cand = await repos.reports.get(f"rep_scale_found_{n_candidates}_0")
    assert cand is not None
    t_raw0 = time.perf_counter()
    for _ in range(n_candidates):
        evaluate_match(lost=lost, found=cand, lost_embedding=vec, found_embedding=vec, settings=settings)
    raw_ms = (time.perf_counter() - t_raw0) * 1000.0

    return {
        "db_candidates": float(n_candidates),
        "bounded_scanned": float(inv_cold.total_candidates_scanned),
        "inv_cold_ms": inv_cold.duration_ms,
        "inv_warm_ms": inv_warm.duration_ms,
        "raw_all_pairs_ms": round(raw_ms, 2),
    }


async def benchmark_api_latency() -> dict[str, float]:
    settings = Settings(app_env="test", storage_backend="memory")
    app = create_app(settings, repos=create_memory_repositories())
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        s = await client.post("/api/v1/session")
        csrf = {"X-CSRF-Token": s.json()["csrf_token"]}

        t_demo0 = time.perf_counter()
        await client.post("/api/v1/demo", headers=csrf)
        demo_ms = (time.perf_counter() - t_demo0) * 1000.0

        dash_times: list[float] = []
        match_times: list[float] = []
        for _ in range(5):
            t0 = time.perf_counter()
            await client.get("/api/v1/dashboard")
            dash_times.append((time.perf_counter() - t0) * 1000.0)

            t1 = time.perf_counter()
            await client.get("/api/v1/matches")
            match_times.append((time.perf_counter() - t1) * 1000.0)

        return {
            "demo_seed_ms": round(demo_ms, 2),
            "dashboard_mean_ms": round(statistics.mean(dash_times), 2),
            "matches_list_mean_ms": round(statistics.mean(match_times), 2),
        }


async def main() -> None:
    print("=== Deterministic Fallback & In-Memory Scale Benchmark ===")
    for size in (40, 100, 500):
        res = await benchmark_candidate_scale(size)
        print(
            f"DB={int(res['db_candidates'])} | bounded_scanned={int(res['bounded_scanned'])} | "
            f"inv_cold={res['inv_cold_ms']:.2f} ms | inv_warm={res['inv_warm_ms']:.2f} ms | "
            f"raw_{int(res['db_candidates'])}_pairs={res['raw_all_pairs_ms']:.2f} ms"
        )
    api_res = await benchmark_api_latency()
    print(
        f"API ASGI latency | POST /demo={api_res['demo_seed_ms']} ms | "
        f"GET /dashboard={api_res['dashboard_mean_ms']} ms | "
        f"GET /matches={api_res['matches_list_mean_ms']} ms"
    )


if __name__ == "__main__":
    asyncio.run(main())
