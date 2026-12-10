"""Isolated evaluator demo endpoint."""

from fastapi import APIRouter, Depends, status

from app.api.deps import AppContainer, get_container, require_csrf_session
from app.models.domain import SessionRecord
from app.schemas.api import DemoSeedResponse

router = APIRouter(prefix="/demo", tags=["Evaluator Demo"])


@router.post("", response_model=DemoSeedResponse, status_code=status.HTTP_201_CREATED)
async def initialize_demo(
    session: SessionRecord = Depends(require_csrf_session),
    container: AppContainer = Depends(get_container),
) -> DemoSeedResponse:
    """Seed an isolated 6-scenario synthetic demo for the current session."""
    await container.rate_limiter.check_and_increment(
        key=f"demo_seed:{session.session_id}",
        limit=10,
        window_seconds=300,
    )
    return await container.demo_seeder.seed_demo(session_id=session.session_id)
