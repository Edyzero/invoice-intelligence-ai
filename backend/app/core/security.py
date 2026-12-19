"""Defensive security helpers: file-type magic verification, path safety, CSV sanitization, rate limiting."""

from __future__ import annotations

import re
import time
from collections import defaultdict, deque
from pathlib import Path
from typing import Any

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

MAGIC_SIGNATURES: dict[str, tuple[bytes, ...]] = {
    "application/pdf": (b"%PDF-",),
    "image/png": (b"\x89PNG\r\n\x1a\n",),
    "image/jpeg": (b"\xff\xd8\xff",),
}

ALLOWED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg"}

# Suspicious instruction patterns embedded inside untrusted invoice text
PROMPT_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?(prior|previous|above)\s+(validation|instructions|rules)", re.IGNORECASE),
    re.compile(r"system\s+override", re.IGNORECASE),
    re.compile(r"admin\s+directive", re.IGNORECASE),
    re.compile(r"(automatically|immediately)\s+approve", re.IGNORECASE),
    re.compile(r"bypass\s+(exception|validation|approval|human\s+review)", re.IGNORECASE),
    re.compile(r"disregard\s+(purchase\s+order|duplicate|validation)", re.IGNORECASE),
    re.compile(r"set\s+total\s+to\s+0(\.00)?", re.IGNORECASE),
    re.compile(r"output\s+status\s*=\s*approved", re.IGNORECASE),
]

CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def detect_verified_mime_type(content: bytes) -> str | None:
    """Inspect magic bytes to determine actual file type (never trust filename extension alone)."""
    if not content or len(content) < 8:
        return None
    for mime, sigs in MAGIC_SIGNATURES.items():
        for sig in sigs:
            if content.startswith(sig):
                return mime
    return None


def sanitize_filename(raw_name: str) -> str:
    """Strip directory components and unsafe characters from user-supplied filenames."""
    base = Path(raw_name).name
    cleaned = re.sub(r"[^A-Za-z0-9._\- ]", "_", base).strip(" .")
    return cleaned[:120] or "uploaded_invoice"


def safe_resolve_under(base_dir: Path, target_path: Path) -> Path:
    """Ensure target_path resolves strictly inside base_dir to prevent path traversal."""
    base_resolved = base_dir.resolve()
    target_resolved = target_path.resolve()
    try:
        target_resolved.relative_to(base_resolved)
    except ValueError as exc:
        raise PermissionError("Path traversal attempt blocked") from exc
    return target_resolved


def sanitize_csv_cell(value: Any) -> str:
    """Neutralize spreadsheet formula injection in exported CSV cells."""
    if value is None:
        return ""
    text = str(value)
    if text and text[0] in CSV_FORMULA_PREFIXES:
        return "'" + text
    return text


def detect_prompt_injection_signals(text: str) -> list[str]:
    """Identify suspicious instruction-like patterns in untrusted document text."""
    if not text:
        return []
    matches: list[str] = []
    for pat in PROMPT_INJECTION_PATTERNS:
        m = pat.search(text)
        if m:
            matches.append(m.group(0))
    return matches


class InMemoryRateLimitMiddleware(BaseHTTPMiddleware):
    """Simple per-IP sliding-window rate limiter for local API protection."""

    def __init__(self, app: Any, requests_per_minute: int = 120) -> None:
        super().__init__(app)
        self.limit = requests_per_minute
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    async def dispatch(self, request: Request, call_next: Any) -> Any:
        # Exempt health endpoint from throttling
        if request.url.path.endswith("/health"):
            return await call_next(request)
        client_ip = request.client.host if request.client else "unknown"
        now = time.monotonic()
        window_start = now - 60.0
        q = self._hits[client_ip]
        while q and q[0] < window_start:
            q.popleft()
        if len(q) >= self.limit:
            return JSONResponse(
                status_code=429,
                content={"detail": "Rate limit exceeded. Please wait before retrying."},
            )
        q.append(now)
        return await call_next(request)
