"""Security helpers: CSRF protection, rate limiting, URL/file validation, safe logging."""

from __future__ import annotations

import hashlib
import hmac
import logging
import os
import re
import secrets
import threading
import time
from collections import defaultdict, deque
from typing import Optional
from urllib.parse import urlparse

from fastapi import HTTPException, Request, Response, status

from config import settings

# Allowed resume file extensions and MIME types
ALLOWED_RESUME_EXTENSIONS = {".pdf", ".docx"}
ALLOWED_RESUME_MIME_TYPES = {
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/octet-stream",  # Some browsers send generic octet-stream for docx
}

# CSV formula injection prefixes
_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")

# Simple secret redaction regex for logs
_REDACT_PATTERN = re.compile(
    r"(password|secret|token|authorization|cookie|api[_-]?key)\s*[:=]\s*['\"]?[^\s'\",;}]+",
    re.IGNORECASE,
)


class SensitiveDataFilter(logging.Filter):
    """Scrub potentially sensitive tokens/passwords from log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            msg = record.getMessage()
            scrubbed = _REDACT_PATTERN.sub(r"\1=[REDACTED]", msg)
            if scrubbed != msg:
                record.msg = scrubbed
                record.args = ()
        except Exception:
            pass
        return True


def configure_logging() -> None:
    """Configure application logging with sensitive data redaction."""
    root_logger = logging.getLogger("careertrack")
    if not root_logger.handlers:
        handler = logging.StreamHandler()
        formatter = logging.Formatter(
            "%(asctime)s | %(levelname)s | %(name)s | %(message)s"
        )
        handler.setFormatter(formatter)
        handler.addFilter(SensitiveDataFilter())
        root_logger.addHandler(handler)
    root_logger.setLevel(getattr(logging, settings.LOG_LEVEL, logging.INFO))


# ---------------------------------------------------------------------------
# CSRF Protection (signed double-submit cookie)
# ---------------------------------------------------------------------------


def generate_csrf_token() -> str:
    """Generate a signed CSRF token suitable for cookie + header/form verification."""
    nonce = secrets.token_urlsafe(24)
    sig = hmac.new(
        settings.CSRF_SECRET.encode("utf-8"),
        nonce.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return f"{nonce}.{sig}"


def verify_csrf_token(token: Optional[str]) -> bool:
    """Verify integrity of a signed CSRF token."""
    if not token or "." not in token:
        return False
    parts = token.split(".", 1)
    if len(parts) != 2:
        return False
    nonce, sig = parts
    expected = hmac.new(
        settings.CSRF_SECRET.encode("utf-8"),
        nonce.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(sig, expected)


def set_csrf_cookie(response: Response, token: Optional[str] = None) -> str:
    """Attach a fresh CSRF cookie to a response."""
    csrf_token = token or generate_csrf_token()
    response.set_cookie(
        key=settings.CSRF_COOKIE_NAME,
        value=csrf_token,
        httponly=False,  # Readable by frontend JS to send in X-CSRF-Token header
        secure=settings.COOKIE_SECURE,
        samesite=settings.COOKIE_SAMESITE,
        path="/",
    )
    return csrf_token


def ensure_csrf_valid(request: Request, submitted_token: Optional[str] = None) -> None:
    """Validate double-submit CSRF cookie vs header/form token for cookie-auth requests."""
    cookie_token = request.cookies.get(settings.CSRF_COOKIE_NAME)
    header_token = submitted_token or request.headers.get("X-CSRF-Token")
    if (
        not cookie_token
        or not header_token
        or not hmac.compare_digest(cookie_token, header_token)
        or not verify_csrf_token(cookie_token)
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid or missing CSRF token. Please refresh the page and try again.",
        )


# ---------------------------------------------------------------------------
# Sliding-window In-Memory Rate Limiter (for authentication endpoints)
# ---------------------------------------------------------------------------


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding-window rate limiter keyed by client IP."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str, max_requests: int, window_seconds: int) -> bool:
        """Return True if request is allowed, False if rate limit exceeded."""
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            dq = self._hits[key]
            while dq and dq[0] < cutoff:
                dq.popleft()
            if len(dq) >= max_requests:
                return False
            dq.append(now)
            return True

    def reset(self) -> None:
        """Clear stored rate-limit buckets (useful in tests)."""
        with self._lock:
            self._hits.clear()


auth_rate_limiter = SlidingWindowRateLimiter()


def enforce_auth_rate_limit(request: Request, scope: str = "auth") -> None:
    """Apply rate limiting to auth endpoints unless disabled via env."""
    if os.getenv("DISABLE_RATE_LIMIT", "").lower() in {"1", "true", "yes"}:
        return
    client_host = request.client.host if request.client else "unknown"
    forwarded_for = request.headers.get("X-Forwarded-For")
    if forwarded_for:
        client_host = forwarded_for.split(",")[0].strip()
    key = f"{scope}:{client_host}"
    allowed = auth_rate_limiter.check(
        key=key,
        max_requests=settings.RATE_LIMIT_AUTH_MAX,
        window_seconds=settings.RATE_LIMIT_AUTH_WINDOW_SECONDS,
    )
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many authentication attempts. Please wait a minute and try again.",
        )


# ---------------------------------------------------------------------------
# Input / Output Safety Validators
# ---------------------------------------------------------------------------


def validate_safe_url(url: Optional[str]) -> Optional[str]:
    """Allow only http/https URLs (or None/empty). Blocks javascript:/data: schemes."""
    if url is None:
        return None
    cleaned = url.strip()
    if not cleaned:
        return None
    parsed = urlparse(cleaned)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        raise ValueError("URL must start with http:// or https:// and include a valid domain.")
    return cleaned


def validate_resume_upload(filename: str, content_type: Optional[str], data: bytes) -> str:
    """Validate uploaded resume file extension, size, and magic bytes. Returns normalized ext."""
    if not filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file must have a valid filename.",
        )

    safe_name = os.path.basename(filename)
    _, ext = os.path.splitext(safe_name)
    ext = ext.lower()

    if ext not in ALLOWED_RESUME_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported file type. Only PDF (.pdf) and Word (.docx) resumes are allowed.",
        )

    if len(data) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )

    if len(data) > settings.MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE
            if hasattr(status, "HTTP_413_CONTENT_TOO_LARGE")
            else 413,
            detail=f"File exceeds maximum allowed size of {settings.MAX_UPLOAD_MB} MB.",
        )

    if content_type and content_type.split(";")[0].strip().lower() not in ALLOWED_RESUME_MIME_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid MIME type for resume upload. Please upload a valid PDF or DOCX file.",
        )

    # Verify magic bytes so renamed executables/scripts are rejected
    if ext == ".pdf" and not data.startswith(b"%PDF"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File content does not match a valid PDF document.",
        )
    if ext == ".docx" and not data.startswith(b"PK\x03\x04"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File content does not match a valid DOCX document.",
        )

    return ext


def sanitize_csv_cell(value: object) -> str:
    """Neutralize spreadsheet formula injection when exporting CSV files."""
    if value is None:
        return ""
    text = str(value)
    if text and text[0] in _CSV_FORMULA_PREFIXES:
        return "'" + text
    return text
