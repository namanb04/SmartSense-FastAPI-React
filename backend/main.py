"""
SmartSense — FastAPI entry point.
==================================
This file is intentionally lean. It only:
  1. Creates the FastAPI app
  2. Adds middleware (CORS)
  3. Registers the three routers
  4. Defines the lifespan (model load/unload)
  5. Adds the /health route and global error handler

All business logic lives in the routers and supporting modules:
  backend/
    config.py          — env vars, constants
    dependencies.py    — auth, rate limiting, model access (Depends)
    models.py          — ML model registry + inference helpers
    db.py              — all Supabase operations
    schemas.py         — all Pydantic models
    routers/
      auth.py          — GET  /auth/me
      analysis.py      — POST /analyze, POST /suggestions
      history.py       — GET/DELETE /history, GET /history/stats

Run (from the smartsense/ project root):
    uvicorn backend.main:app --reload --port 8000

Interactive API docs:
    http://localhost:8000/docs     ← Swagger UI  (test every endpoint here)
    http://localhost:8000/redoc   ← ReDoc alternative
"""

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .config import ALLOWED_ORIGINS
from .models import load_all_models, unload_all_models
from .routers import analysis, auth, history

log = logging.getLogger("smartsense")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
)


# ---------------------------------------------------------------------------
# Lifespan — model loading on startup, cleanup on shutdown
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Runs load_all_models() in a thread pool so the 30-60 s BERT download/load
    does not block the async event loop. Other requests (e.g. /health) remain
    responsive during loading.

    /analyze returns HTTP 503 until the models are ready — React polls /health
    and shows a 'Models loading…' banner until bert=true.
    """
    log.info("SmartSense API starting up…")
    loop = asyncio.get_event_loop()
    await loop.run_in_executor(None, load_all_models)
    log.info("Startup complete — ready to serve requests")

    yield   # ← app runs here

    log.info("SmartSense API shutting down…")
    unload_all_models()


# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------

app = FastAPI(
    title="SmartSense API",
    description=(
        "Multimodal stress detection — BERT text model + VoiceStressCNN + Gemini coping suggestions. "
        "Not a medical diagnosis tool."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

# ── CORS ─────────────────────────────────────────────────────────────────────
# In dev: allow Vite (5173) and CRA (3000).
# In prod: set ALLOWED_ORIGINS=https://your-frontend.com in .env
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Retry-After"],
)

# ── Routers ───────────────────────────────────────────────────────────────────
app.include_router(auth.router)
app.include_router(analysis.router)
app.include_router(history.router)


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------

@app.get("/health", tags=["system"])
def health():
    """
    Liveness + readiness probe.

    React polls this on app load and after triggering analysis:
        {
            "status": "ok",
            "models": {
                "bert":        true,   ← false while loading, show banner
                "tokenizer":   true,
                "voice_model": true    ← false = text-only mode, show info
            }
        }

    voice_model=false is not an error — the app still works in text-only mode.
    bert=false means /analyze will return 503 — show a loading indicator.
    """
    # Import the live module-level variables (updated by load_all_models)
    from .models import _bert_model, _tokenizer, _voice_model   # noqa: PLC0415
    return {
        "status": "ok",
        "models": {
            "bert":        _bert_model  is not None,
            "tokenizer":   _tokenizer   is not None,
            "voice_model": _voice_model is not None,
        },
    }


# ---------------------------------------------------------------------------
# Global error handler — catches anything not caught by a route
# ---------------------------------------------------------------------------

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    log.error(
        "Unhandled exception on %s %s: %s",
        request.method, request.url.path, exc,
        exc_info=True,
    )
    return JSONResponse(
        status_code=500,
        content={"detail": "An unexpected server error occurred. Check server logs."},
    )
