"""Aggregate versioned API v1 router."""

from fastapi import APIRouter

from app.api.v1 import (
    analysis,
    claims,
    dashboard,
    demo,
    detective,
    investigations,
    matches,
    notifications,
    reports,
    session,
)

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(session.router)
api_v1_router.include_router(analysis.router)
api_v1_router.include_router(reports.router)
api_v1_router.include_router(investigations.router)
api_v1_router.include_router(matches.router)
api_v1_router.include_router(claims.router)
api_v1_router.include_router(notifications.router)
api_v1_router.include_router(detective.router)
api_v1_router.include_router(dashboard.router)
api_v1_router.include_router(demo.router)
