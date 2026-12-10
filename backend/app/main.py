"""FastAPI application entrypoint, security middleware, and single-container SPA static serving."""

import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from app.api.deps import AppContainer, build_container
from app.api.v1 import health
from app.api.v1.router import api_v1_router
from app.core.config import Settings, get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging, get_logger, request_id_ctx
from app.repositories.base import RepositoryRegistry
from app.services.ai.base import AIProvider

logger = get_logger(__name__)


def _resolve_frontend_dist() -> Path | None:
    candidates = [
        Path(__file__).resolve().parents[2] / "frontend" / "dist",
        Path(__file__).resolve().parents[3] / "frontend" / "dist",
    ]
    for candidate in candidates:
        if (candidate / "index.html").is_file():
            return candidate.resolve()
    return None


def create_app(
    settings: Settings | None = None,
    *,
    repos: RepositoryRegistry | None = None,
    ai_provider: AIProvider | None = None,
) -> FastAPI:
    cfg = settings or get_settings()
    configure_logging(cfg.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        logger.info(
            "Starting Reclaim AI service",
            extra={
                "extra_fields": {
                    "app_env": cfg.app_env,
                    "storage_backend": cfg.storage_backend,
                    "gemini_configured": cfg.is_gemini_configured,
                }
            },
        )
        try:
            yield
        finally:
            if app.state.container.db_engine is not None:
                await app.state.container.db_engine.dispose()
            logger.info("Shutting down Reclaim AI service")

    app = FastAPI(
        title="Reclaim AI — Autonomous Multimodal Lost & Found Detective",
        version="1.0.0",
        description="Multimodal AI investigation, hybrid evidence matching, and privacy-preserving recovery platform.",
        lifespan=lifespan,
    )

    container: AppContainer = build_container(cfg, repos=repos, ai_provider=ai_provider)
    app.state.container = container

    register_exception_handlers(app)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-CSRF-Token", "X-Request-ID"],
    )

    @app.middleware("http")
    async def request_context_and_security_headers(request: Request, call_next) -> Response:
        req_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:16]
        token = request_id_ctx.set(req_id)
        try:
            path = request.url.path
            content_length_hdr = request.headers.get("Content-Length")
            if content_length_hdr and path.startswith("/api/"):
                try:
                    content_length = int(content_length_hdr)
                except ValueError:
                    content_length = -1
                if content_length < 0:
                    return JSONResponse(
                        status_code=400,
                        content={
                            "error": "invalid_content_length",
                            "message": "Invalid Content-Length header.",
                            "request_id": req_id,
                        },
                    )
                max_allowed = (
                    cfg.max_upload_bytes * cfg.max_images_per_report + 1_048_576
                    if path.startswith(("/api/v1/media", "/api/v1/analysis"))
                    else cfg.max_json_body_bytes
                )
                if content_length > max_allowed:
                    return JSONResponse(
                        status_code=413,
                        content={
                            "error": "payload_too_large",
                            "message": "Request payload exceeds maximum allowed size limit.",
                            "request_id": req_id,
                        },
                    )

            response = await call_next(request)
        finally:
            request_id_ctx.reset(token)

        response.headers["X-Request-ID"] = req_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "img-src 'self' data: blob:; "
            "style-src 'self' 'unsafe-inline'; "
            "script-src 'self' https://www.googletagmanager.com; "
            "connect-src 'self' https://www.google-analytics.com https://region1.google-analytics.com "
            "https://analytics.google.com https://firebase.googleapis.com "
            "https://firebaseinstallations.googleapis.com; "
            "frame-ancestors 'none'; "
            "base-uri 'self'; "
            "form-action 'self'"
        )
        if request.url.path.startswith("/api/"):
            if "Cache-Control" not in response.headers:
                response.headers["Cache-Control"] = "private, no-store, max-age=0"
                response.headers["Pragma"] = "no-cache"
            vary = response.headers.get("Vary", "")
            if "Cookie" not in vary:
                response.headers["Vary"] = f"{vary}, Cookie".strip(", ")
        if cfg.app_env == "production":
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response

    app.include_router(health.router)
    app.include_router(api_v1_router)

    dist_dir = _resolve_frontend_dist()
    if dist_dir is not None:
        assets_dir = dist_dir / "assets"
        if assets_dir.is_dir():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="frontend-assets")

        @app.get("/{full_path:path}", include_in_schema=False)
        async def serve_spa(full_path: str):
            # Never hijack API or operational paths
            if full_path.startswith(("api/", "health", "ready", "docs", "openapi.json", "redoc")):
                return JSONResponse(status_code=404, content={"error": "not_found"})

            requested = (dist_dir / full_path).resolve()
            if full_path and requested.is_file() and dist_dir in requested.parents:
                return FileResponse(requested)
            return FileResponse(dist_dir / "index.html")

    return app


app = create_app()
