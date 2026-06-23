"""
dependencies.py — Reusable FastAPI dependencies for SmartSense.

Everything here is injected via Depends(...) in route handlers.
Keeping dependencies in one file means auth logic, rate-limit logic,
and model access are each defined once and referenced everywhere.

Usage in a route:
    from backend.dependencies import get_current_user, require_models, check_rate_limit

    @app.post("/analyze")
    async def analyze(
        user:   dict  = Depends(get_current_user),
        models: tuple = Depends(require_models),
        _:      None  = Depends(check_rate_limit),
    ):
        tokenizer, bert_model, voice_model = models
        ...
"""

import time
from collections import defaultdict
from threading import Lock
from typing import Optional

from fastapi import Depends, HTTPException, Request, status
from supabase import create_client

from .config import (
    ANALYZE_RATE_LIMIT,
    SUPABASE_ANON_KEY,
    SUPABASE_URL,
)

supabase = create_client(
    SUPABASE_URL,
    SUPABASE_ANON_KEY,
)


def _extract_bearer(request: Request) -> str:
    header = request.headers.get("Authorization", "")

    if not header.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or malformed Authorization header",
        )

    return header.removeprefix("Bearer ").strip()


def _decode_jwt(token: str) -> dict:
    """
    Validate a Supabase access token and return
    a payload compatible with the old implementation.
    """
    try:
        response = supabase.auth.get_user(token)

        if not response.user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token",
            )

        return {
            "sub": response.user.id,
            "email": response.user.email or "",
        }

    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid or expired token: {exc}",
        )


def get_current_user(request: Request) -> dict:
    token = _extract_bearer(request)
    return _decode_jwt(token)


# ---------------------------------------------------------------------------
# Model access
# ---------------------------------------------------------------------------
# The actual model objects live in models.py (_tokenizer, _bert_model, etc.)
# We import them lazily here to avoid circular imports.

def require_models() -> tuple:
    """
    FastAPI dependency — returns (tokenizer, bert_model, voice_model).
    Raises HTTP 503 if the text models haven't finished loading yet.
    voice_model may be None (text-only fallback) — routes must handle that.

    Inject:
        models: tuple = Depends(require_models)
        tokenizer, bert_model, voice_model = models
    """
    from .models import _bert_model, _tokenizer, _voice_model   # noqa: PLC0415

    if _bert_model is None or _tokenizer is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "ML models are still loading. "
                "Check GET /health for readiness and retry in a moment."
            ),
        )
    return (_tokenizer, _bert_model, _voice_model)


def get_optional_user(request: Request) -> Optional[dict]:
    header = request.headers.get("Authorization", "")

    if not header.startswith("Bearer "):
        return None

    token = header.removeprefix("Bearer ").strip()

    try:
        return _decode_jwt(token)
    except HTTPException:
        return None


# ---------------------------------------------------------------------------
# Rate limiting (in-memory, per user UUID, per minute)
# ---------------------------------------------------------------------------
# This is intentionally simple — appropriate for a personal or small-team app.
# For production scale, replace with Redis-backed slowapi or similar.

_rate_limit_store: dict[str, list[float]] = defaultdict(list)
_rate_limit_lock  = Lock()


def check_rate_limit(user: dict = Depends(get_current_user)) -> None:
    """
    FastAPI dependency — enforces ANALYZE_RATE_LIMIT calls per user per minute.
    Raises HTTP 429 if the user has exceeded the limit.

    Uses a sliding window: only timestamps within the last 60 seconds count.

    Inject alongside get_current_user in expensive routes:
        _: None = Depends(check_rate_limit)
    Note: get_current_user is already called inside check_rate_limit via Depends,
    so you don't need to declare both — check_rate_limit alone is sufficient.
    """
    user_id = user["sub"]
    now     = time.monotonic()
    window  = 60.0   # seconds

    with _rate_limit_lock:
        # Drop timestamps older than the window
        timestamps = [t for t in _rate_limit_store[user_id] if now - t < window]
        if len(timestamps) >= ANALYZE_RATE_LIMIT:
            oldest    = timestamps[0]
            retry_in  = int(window - (now - oldest)) + 1
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=(
                    f"Rate limit: max {ANALYZE_RATE_LIMIT} analyses per minute. "
                    f"Retry in {retry_in} seconds."
                ),
                headers={"Retry-After": str(retry_in)},
            )
        timestamps.append(now)
        _rate_limit_store[user_id] = timestamps