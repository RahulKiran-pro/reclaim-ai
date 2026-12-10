"""Structured JSON logging with request correlation IDs and secret redaction."""

import contextvars
import json
import logging
import re
import sys
from datetime import UTC, datetime
from typing import Any

request_id_ctx: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")

_REDACT_KEYS = frozenset(
    {
        "api_key",
        "gemini_api_key",
        "session_secret",
        "database_url",
        "secret",
        "password",
        "answer",
        "expected_answer",
        "answer_hash",
        "authorization",
        "cookie",
        "reclaim_session",
        "csrf_token",
        "token",
        "confidential_details",
        "contact_info",
    }
)

_SECRET_PATTERN = re.compile(
    r"(AIza[0-9A-Za-z_-]{20,}|scrypt\$[^\s\"']+|postgres(?:ql)?(?:\+\w+)?://[^:\s/]+:[^@\s]+@)"
)


def redact_value(value: Any) -> Any:
    """Recursively redact sensitive fields and credential-like strings."""
    if isinstance(value, dict):
        return {k: ("[REDACTED]" if str(k).lower() in _REDACT_KEYS else redact_value(v)) for k, v in value.items()}
    if isinstance(value, list):
        return [redact_value(item) for item in value]
    if isinstance(value, str):
        return _SECRET_PATTERN.sub("[REDACTED]", value)
    return value


class JsonFormatter(logging.Formatter):
    """Emit structured JSON log records safe for Cloud Logging."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "request_id": request_id_ctx.get(),
            "message": redact_value(record.getMessage()),
        }
        extra = getattr(record, "extra_fields", None)
        if isinstance(extra, dict):
            payload["details"] = redact_value(extra)
        if record.exc_info and record.exc_info[0] is not None:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def configure_logging(level: str = "INFO") -> None:
    """Configure root logger for structured output."""
    root = logging.getLogger()
    root.setLevel(getattr(logging, level.upper(), logging.INFO))
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root.handlers = [handler]


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
