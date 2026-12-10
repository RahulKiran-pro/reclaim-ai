"""Health and readiness endpoints."""

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse

from app.api.deps import AppContainer, get_container
from app.core.logging import get_logger
from app.db.session import check_database_connectivity

router = APIRouter(tags=["Health"])
logger = get_logger(__name__)


@router.get("/health")
async def health_check() -> dict[str, str]:
    return {"status": "ok", "service": "reclaim-ai"}


@router.get("/ready")
async def readiness_check(container: AppContainer = Depends(get_container)):
    provider_status = "live_gemini" if container.settings.is_gemini_configured else "deterministic_fallback"
    db_status = "in_memory" if container.repos.backend_name == "memory" else "configured"

    if container.db_engine is not None:
        try:
            ok = await check_database_connectivity(container.db_engine)
            db_status = "connected" if ok else "unreachable"
        except Exception:
            logger.exception("Database readiness check failed")
            return JSONResponse(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                content={
                    "status": "unready",
                    "storage_backend": container.repos.backend_name,
                    "database": "unreachable",
                    "gemini_configured": container.settings.is_gemini_configured,
                    "provider_status": provider_status,
                    "app_env": container.settings.app_env,
                },
            )

    return {
        "status": "ready",
        "storage_backend": container.repos.backend_name,
        "database": db_status,
        "gemini_configured": container.settings.is_gemini_configured,
        "provider_status": provider_status,
        "app_env": container.settings.app_env,
    }
