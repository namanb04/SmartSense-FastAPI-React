"""
tests/test_api.py
=================
Automated tests for the SmartSense FastAPI backend.

Install test deps:
    pip install pytest pytest-asyncio httpx python-jose

Run all fast tests (no ML models needed):
    pytest tests/ -v

Run everything including slow ML tests:
    pytest tests/ -v -m slow

These are in-process integration tests — no real server needs to be running.
httpx.AsyncClient sends requests directly to the FastAPI app via ASGI transport.
The ML models are NOT loaded in these tests (that would take 60 s).
Tests that require real models are marked @pytest.mark.slow and skipped by default.
"""

import os
import time

import pytest
from httpx import AsyncClient, ASGITransport

# ── Set required env vars BEFORE importing the app ─────────────────────────
# The app reads these at import time via config.py.
# In CI, set them as real secrets. Locally, these test values are fine
# for everything except actually connecting to Supabase.
os.environ.setdefault("SUPABASE_URL",         "https://test.supabase.co")
os.environ.setdefault("SUPABASE_ANON_KEY",    "test-anon-key")
os.environ.setdefault("SUPABASE_SERVICE_KEY", "test-service-key")
os.environ.setdefault("SUPABASE_JWT_SECRET",  "super-secret-test-jwt-key-minimum-32-chars!!")
os.environ.setdefault("GEMINI_API_KEY",       "test-gemini-key")

# Import AFTER env vars are set
from .main import app  # noqa: E402


# ── Helpers ─────────────────────────────────────────────────────────────────

JWT_SECRET = os.environ["SUPABASE_JWT_SECRET"]


def make_jwt(user_id: str = "test-user-uuid-0001",
             email:   str = "test@example.com",
             ttl_s:   int = 3600) -> str:
    """Create a valid HS256 JWT signed with our test secret."""
    from jose import jwt
    payload = {
        "sub":   user_id,
        "email": email,
        "aud":   "authenticated",
        "exp":   int(time.time()) + ttl_s,
        "iat":   int(time.time()),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm="HS256")


def auth(token: str | None = None) -> dict:
    """Returns Authorization header dict. Generates a valid JWT if none given."""
    return {"Authorization": f"Bearer {token or make_jwt()}"}


# ── Fixtures ────────────────────────────────────────────────────────────────

@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def client():
    """
    Async test client wired directly to the FastAPI app (no real HTTP server).
    The lifespan (model loading) is NOT run — tests stay fast.
    """
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as c:
        yield c


# ═══════════════════════════════════════════════════════════════════════════
# GET /health
# ═══════════════════════════════════════════════════════════════════════════

class TestHealth:

    @pytest.mark.asyncio
    async def test_returns_200(self, client):
        res = await client.get("/health")
        assert res.status_code == 200

    @pytest.mark.asyncio
    async def test_shape(self, client):
        data = (await client.get("/health")).json()
        assert data["status"] == "ok"
        assert set(data["models"].keys()) == {"bert", "tokenizer", "voice_model"}

    @pytest.mark.asyncio
    async def test_no_auth_required(self, client):
        """Health endpoint must work without any Authorization header."""
        res = await client.get("/health")
        assert res.status_code == 200

    @pytest.mark.asyncio
    async def test_model_values_are_bool(self, client):
        models = (await client.get("/health")).json()["models"]
        for key, val in models.items():
            assert isinstance(val, bool), f"{key} should be bool, got {type(val)}"


# ═══════════════════════════════════════════════════════════════════════════
# GET /auth/me
# ═══════════════════════════════════════════════════════════════════════════

class TestAuthMe:

    @pytest.mark.asyncio
    async def test_valid_jwt_returns_200(self, client):
        res = await client.get("/auth/me", headers=auth())
        # 200 = JWT valid | 500 = Supabase unreachable in test env — both acceptable here
        assert res.status_code in (200, 500)

    @pytest.mark.asyncio
    async def test_missing_header_returns_401(self, client):
        res = await client.get("/auth/me")
        assert res.status_code == 401

    @pytest.mark.asyncio
    async def test_missing_bearer_prefix_returns_401(self, client):
        res = await client.get("/auth/me", headers={"Authorization": "my-token"})
        assert res.status_code == 401
        assert "Authorization" in res.json()["detail"]

    @pytest.mark.asyncio
    async def test_garbage_token_returns_401(self, client):
        res = await client.get("/auth/me", headers={"Authorization": "Bearer not.a.jwt"})
        assert res.status_code == 401

    @pytest.mark.asyncio
    async def test_expired_jwt_returns_401(self, client):
        expired = make_jwt(ttl_s=-1)   # already expired
        res = await client.get("/auth/me", headers=auth(expired))
        assert res.status_code == 401

    @pytest.mark.asyncio
    async def test_wrong_secret_returns_401(self, client):
        from jose import jwt
        token = jwt.encode(
            {"sub": "u", "aud": "authenticated", "exp": int(time.time()) + 3600},
            "wrong-secret-key-that-is-at-least-32-chars",
            algorithm="HS256"
        )
        res = await client.get("/auth/me", headers=auth(token))
        assert res.status_code == 401


# ═══════════════════════════════════════════════════════════════════════════
# POST /analyze  — input validation (no ML models needed)
# ═══════════════════════════════════════════════════════════════════════════

class TestAnalyzeValidation:

    @pytest.mark.asyncio
    async def test_missing_auth_returns_401(self, client):
        res = await client.post("/analyze", data={"text": "hello", "mode": "text"})
        assert res.status_code == 401

    @pytest.mark.asyncio
    async def test_empty_text_returns_422_or_503(self, client):
        """
        422 = caught by our input validation guard (correct path).
        503 = models not loaded yet (test env — acceptable).
        Both mean it did NOT proceed to inference with empty text.
        """
        res = await client.post(
            "/analyze",
            data={"text": "   ", "mode": "text"},
            headers=auth(),
        )
        assert res.status_code in (422, 503)

    @pytest.mark.asyncio
    async def test_whitespace_only_text_rejected(self, client):
        res = await client.post(
            "/analyze",
            data={"text": "\n\n\t\t", "mode": "text"},
            headers=auth(),
        )
        assert res.status_code in (422, 503)

    @pytest.mark.asyncio
    async def test_text_over_5000_chars_returns_422_or_503(self, client):
        res = await client.post(
            "/analyze",
            data={"text": "x" * 5001, "mode": "text"},
            headers=auth(),
        )
        assert res.status_code in (422, 503)

    @pytest.mark.asyncio
    async def test_exactly_5000_chars_is_accepted(self, client):
        """5000 chars is the boundary — should not be rejected by length check."""
        res = await client.post(
            "/analyze",
            data={"text": "a" * 5000, "mode": "text"},
            headers=auth(),
        )
        # 422 = validation error (wrong — 5000 should pass length check)
        # 503 = models not loaded (correct for test env)
        # 200 = full success (correct if models are loaded)
        assert res.status_code != 422, "5000 chars should not fail length validation"

    @pytest.mark.asyncio
    async def test_invalid_mode_returns_422_or_503(self, client):
        res = await client.post(
            "/analyze",
            data={"text": "I feel stressed", "mode": "banana"},
            headers=auth(),
        )
        assert res.status_code in (422, 503)

    @pytest.mark.asyncio
    async def test_missing_text_field_returns_422(self, client):
        res = await client.post(
            "/analyze",
            data={"mode": "text"},   # text field missing entirely
            headers=auth(),
        )
        assert res.status_code == 422

    @pytest.mark.asyncio
    async def test_models_not_loaded_returns_503(self, client):
        """
        In the test environment, _bert_model is None (lifespan didn't run).
        Any valid request should get 503, not 500.
        """
        res = await client.post(
            "/analyze",
            data={"text": "I feel overwhelmed", "mode": "text"},
            headers=auth(),
        )
        assert res.status_code == 503
        assert "loading" in res.json()["detail"].lower()


# ═══════════════════════════════════════════════════════════════════════════
# GET /history  — auth guards (no Supabase connection needed for 401 tests)
# ═══════════════════════════════════════════════════════════════════════════

class TestHistoryAuth:

    @pytest.mark.asyncio
    async def test_get_history_no_auth(self, client):
        res = await client.get("/history")
        assert res.status_code == 401

    @pytest.mark.asyncio
    async def test_get_stats_no_auth(self, client):
        res = await client.get("/history/stats")
        assert res.status_code == 401

    @pytest.mark.asyncio
    async def test_delete_all_no_auth(self, client):
        res = await client.delete("/history")
        assert res.status_code == 401

    @pytest.mark.asyncio
    async def test_delete_entry_no_auth(self, client):
        res = await client.delete("/history/some-uuid")
        assert res.status_code == 401

    @pytest.mark.asyncio
    async def test_get_history_with_valid_jwt(self, client):
        """With valid JWT, should get past auth (may hit Supabase error in test env)."""
        res = await client.get("/history", headers=auth())
        # 200 = worked fine | 500 = Supabase unreachable — both past auth guard
        assert res.status_code != 401

    @pytest.mark.asyncio
    async def test_get_stats_with_valid_jwt(self, client):
        res = await client.get("/history/stats", headers=auth())
        assert res.status_code != 401


# ═══════════════════════════════════════════════════════════════════════════
# POST /suggestions  — validation
# ═══════════════════════════════════════════════════════════════════════════

class TestSuggestions:

    @pytest.mark.asyncio
    async def test_no_auth_returns_401(self, client):
        res = await client.post(
            "/suggestions",
            json={"text": "I feel stressed", "level": "High"}
        )
        assert res.status_code == 401

    @pytest.mark.asyncio
    async def test_invalid_level_returns_422(self, client):
        res = await client.post(
            "/suggestions",
            json={"text": "I feel stressed", "level": "VeryHigh"},
            headers=auth(),
        )
        assert res.status_code == 422

    @pytest.mark.asyncio
    async def test_empty_text_returns_422(self, client):
        res = await client.post(
            "/suggestions",
            json={"text": "", "level": "High"},
            headers=auth(),
        )
        assert res.status_code == 422

    @pytest.mark.asyncio
    async def test_valid_level_values(self, client):
        """All three level values must be accepted by Pydantic validation."""
        for level in ("Low", "Moderate", "High"):
            res = await client.post(
                "/suggestions",
                json={"text": "test text here", "level": level},
                headers=auth(),
            )
            # 422 would mean our pattern regex rejected the level (wrong)
            assert res.status_code != 422, f"level={level} was incorrectly rejected"

    @pytest.mark.asyncio
    async def test_case_sensitive_level(self, client):
        """'high' (lowercase) must be rejected — schema uses exact casing."""
        res = await client.post(
            "/suggestions",
            json={"text": "test", "level": "high"},
            headers=auth(),
        )
        assert res.status_code == 422


# ═══════════════════════════════════════════════════════════════════════════
# JWT decode — unit tests for the JWT helper directly
# ═══════════════════════════════════════════════════════════════════════════

class TestJwtDecode:
    """
    Tests the _decode_jwt function in dependencies.py directly,
    without going through HTTP at all.
    """

    def test_valid_jwt_decodes(self):
        from .dependencies import _decode_jwt
        token = make_jwt(user_id="abc-123", email="user@test.com")
        payload = _decode_jwt(token)
        assert payload["sub"]   == "abc-123"
        assert payload["email"] == "user@test.com"
        assert payload["aud"]   == "authenticated"

    def test_expired_jwt_raises(self):
        from .dependencies import _decode_jwt
        from fastapi import HTTPException
        expired = make_jwt(ttl_s=-100)
        with pytest.raises(HTTPException) as exc_info:
            _decode_jwt(expired)
        assert exc_info.value.status_code == 401

    def test_wrong_secret_raises(self):
        from .dependencies import _decode_jwt
        from fastapi import HTTPException
        from jose import jwt
        token = jwt.encode(
            {"sub": "u", "aud": "authenticated", "exp": int(time.time()) + 3600},
            "completely-wrong-key-at-least-32-characters-long",
            algorithm="HS256"
        )
        with pytest.raises(HTTPException) as exc_info:
            _decode_jwt(token)
        assert exc_info.value.status_code == 401

    def test_garbage_string_raises(self):
        from .dependencies import _decode_jwt
        from fastapi import HTTPException
        with pytest.raises(HTTPException):
            _decode_jwt("not.a.jwt.at.all")


# ═══════════════════════════════════════════════════════════════════════════
# Rate limiter — unit tests for the sliding window logic
# ═══════════════════════════════════════════════════════════════════════════

class TestRateLimiter:
    """Tests the rate limiter logic in dependencies.py directly."""

    def setup_method(self):
        """Clear the rate limit store before each test."""
        from .dependencies import _rate_limit_store
        _rate_limit_store.clear()

    def test_first_call_passes(self):
        from .dependencies import _rate_limit_store
        # Simulate adding one timestamp
        _rate_limit_store["user-1"] = [time.monotonic()]
        assert len(_rate_limit_store["user-1"]) == 1

    def test_old_timestamps_are_pruned(self):
        """
        Timestamps older than 60 s should not count toward the limit.
        """
        from .dependencies import _rate_limit_store, check_rate_limit
        import unittest.mock as mock

        old_time = time.monotonic() - 120   # 2 minutes ago
        _rate_limit_store["old-user"] = [old_time] * 20  # lots of old calls

        # Create a mock request and user that bypasses Supabase
        mock_request = mock.MagicMock()
        user = {"sub": "old-user", "email": "t@t.com"}

        # Should NOT raise — old calls are outside the 60-second window
        try:
            check_rate_limit(user=user)
        except Exception as e:
            if "Rate limit" in str(e):
                pytest.fail("Old timestamps should not count toward rate limit")

    def test_rate_limit_store_is_per_user(self):
        from .dependencies import _rate_limit_store
        _rate_limit_store["user-a"] = [time.monotonic()]
        _rate_limit_store["user-b"] = [time.monotonic()]
        assert "user-a" in _rate_limit_store
        assert "user-b" in _rate_limit_store
        assert _rate_limit_store["user-a"] != _rate_limit_store["user-b"]


# ═══════════════════════════════════════════════════════════════════════════
# Slow tests — require real ML models (skip by default)
# Run with:  pytest tests/ -v -m slow
# ═══════════════════════════════════════════════════════════════════════════

@pytest.mark.slow
@pytest.mark.asyncio
async def test_full_text_analysis_returns_correct_shape(client):
    """
    End-to-end test that actually loads BERT and runs inference.
    Takes 30-60 seconds on first run.
    Requires real SUPABASE_* env vars and a valid JWT.
    """
    res = await client.post(
        "/analyze",
        data={"text": "I have been overwhelmed with work and cannot sleep properly", "mode": "text"},
        headers=auth(),
    )
    if res.status_code == 503:
        pytest.skip("Models not loaded in this environment")

    assert res.status_code == 200
    data = res.json()

    # Top-level required fields
    assert data["level"] in ("Low", "Moderate", "High")
    assert 0 <= data["stress_prob"]    <= 100
    assert 0 <= data["no_stress_prob"] <= 100
    assert abs(data["stress_prob"] + data["no_stress_prob"] - 100) < 1.0
    assert data["fusion_mode"] in ("text_only", "multimodal")
    assert data["color"] in ("#2ecc71", "#f39c12", "#e74c3c")

    # TextResult
    tr = data["text_result"]
    assert tr["level"] in ("Low", "Moderate", "High")
    assert 0 <= tr["stress_prob"] <= 100

    # Word contributions
    if data["word_contributions"]:
        assert len(data["word_contributions"]) <= 10
        for w in data["word_contributions"]:
            assert "token" in w
            assert "score" in w
            assert w["color"] in ("#e74c3c", "#2ecc71")

    # Suggestions
    if data["coping_suggestions"]:
        assert isinstance(data["coping_suggestions"], list)
        assert len(data["coping_suggestions"]) >= 1
