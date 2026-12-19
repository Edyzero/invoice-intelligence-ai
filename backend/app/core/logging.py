"""Structured JSON logging with secret and document-content sanitization."""

from __future__ import annotations

import json
import logging
import re
from datetime import UTC, datetime
from typing import Any

SENSITIVE_KEY_PATTERN = re.compile(
    r"(api[_-]?key|secret|token|password|authorization|credential|cookie)", re.IGNORECASE
)
SECRET_VALUE_PATTERN = re.compile(r"(AIza[0-9A-Za-z\-_]{20,}|sk-[0-9A-Za-z]{20,}|ghp_[0-9A-Za-z]{20,})")


def sanitize_log_value(key: str, value: Any) -> Any:
    """Redact credentials, API keys, and oversized raw text payloads."""
    if SENSITIVE_KEY_PATTERN.search(key):
        return "[REDACTED]"
    if isinstance(value, str):
        redacted = SECRET_VALUE_PATTERN.sub("[REDACTED_SECRET]", value)
        if len(redacted) > 300:
            return redacted[:300] + "...[truncated]"
        return redacted
    if isinstance(value, dict):
        return {str(k): sanitize_log_value(str(k), v) for k, v in value.items()}
    if isinstance(value, list):
        return [sanitize_log_value(key, v) for v in value[:25]]
    return value


class SanitizedJsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": sanitize_log_value("message", record.getMessage()),
        }
        extra_data = getattr(record, "structured", None)
        if isinstance(extra_data, dict):
            payload["data"] = sanitize_log_value("data", extra_data)
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)[:1000]
        return json.dumps(payload, default=str)


def configure_logging(level: str = "INFO") -> None:
    root = logging.getLogger()
    root.setLevel(getattr(logging, level.upper(), logging.INFO))
    if not root.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(SanitizedJsonFormatter())
        root.addHandler(handler)
    else:
        for h in root.handlers:
            h.setFormatter(SanitizedJsonFormatter())


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
