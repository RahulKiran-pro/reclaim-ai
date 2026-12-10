"""Health and readiness endpoints."""

from fastapi import APIRouter, Depends

from app.api.deps import AppContainer, get_container

router = APIRouter(tags=["Health"])


@router.get("/health")
async def health_check() -> dict[str, str]:
    return {"status": "ok", "service": "reclaim-ai"}


@router.get("/ready")
async def readiness_check(container: AppContainer = Depends(get_container)) -> dict[str, object]:
    provider_status = "live_gemini" if container.settings.is_gemini_configured else "deterministic_fallback"
    return {
        "status": "ready",
        "storage_backend": container.repos.backend_name,
        "gemini_configured": container.settings.is_gemini_configured,
        "provider_status": provider_status,
        "app_env": container.settings.app_env,
    }
