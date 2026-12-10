"""Consistent API exception hierarchy and safe error handlers."""

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.core.logging import get_logger, request_id_ctx

logger = get_logger(__name__)


class ErrorResponse(BaseModel):
    """Standard error envelope returned across all API routes."""

    error: str
    message: str
    request_id: str
    details: dict | list | None = None


class AppError(Exception):
    """Base domain exception mapped to structured HTTP error responses."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int = status.HTTP_400_BAD_REQUEST,
        error_code: str = "bad_request",
        details: dict | list | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.error_code = error_code
        self.details = details


class UnauthorizedError(AppError):
    def __init__(self, message: str = "Authentication required.") -> None:
        super().__init__(message, status_code=status.HTTP_401_UNAUTHORIZED, error_code="unauthorized")


class ForbiddenError(AppError):
    def __init__(self, message: str = "You do not have permission for this action.") -> None:
        super().__init__(message, status_code=status.HTTP_403_FORBIDDEN, error_code="forbidden")


class NotFoundError(AppError):
    def __init__(self, message: str = "Requested resource was not found.") -> None:
        super().__init__(message, status_code=status.HTTP_404_NOT_FOUND, error_code="not_found")


class ConflictError(AppError):
    def __init__(self, message: str = "Operation conflicts with current state.") -> None:
        super().__init__(message, status_code=status.HTTP_409_CONFLICT, error_code="conflict")


class RateLimitError(AppError):
    def __init__(self, message: str = "Too many requests. Please try again later.") -> None:
        super().__init__(
            message,
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            error_code="rate_limit_exceeded",
        )


class ValidationAppError(AppError):
    def __init__(self, message: str, details: dict | list | None = None) -> None:
        super().__init__(
            message,
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            error_code="validation_error",
            details=details,
        )


def register_exception_handlers(app: FastAPI) -> None:
    """Register global safe exception handlers so internal stack traces never leak."""

    @app.exception_handler(AppError)
    async def handle_app_error(_request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=ErrorResponse(
                error=exc.error_code,
                message=exc.message,
                request_id=request_id_ctx.get(),
                details=exc.details,
            ).model_dump(),
        )

    @app.exception_handler(HTTPException)
    async def handle_http_error(_request: Request, exc: HTTPException) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=ErrorResponse(
                error="http_error",
                message=str(exc.detail),
                request_id=request_id_ctx.get(),
            ).model_dump(),
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
        safe_errors = [
            {
                "field": ".".join(str(part) for part in err.get("loc", [])),
                "message": err.get("msg", "Invalid input"),
                "type": err.get("type", "value_error"),
            }
            for err in exc.errors()
        ]
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content=ErrorResponse(
                error="validation_error",
                message="Request validation failed.",
                request_id=request_id_ctx.get(),
                details=safe_errors,
            ).model_dump(),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        logger.exception(
            "Unhandled server exception",
            extra={"extra_fields": {"path": request.url.path, "method": request.method}},
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=ErrorResponse(
                error="internal_server_error",
                message="An unexpected error occurred. Reference the request_id for diagnostics.",
                request_id=request_id_ctx.get(),
            ).model_dump(),
        )
