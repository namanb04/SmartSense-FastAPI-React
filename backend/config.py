"""
config.py — Environment configuration for SmartSense FastAPI backend.

Loads .env automatically, validates that required vars are present,
and exposes typed constants used by the rest of the backend.

If a required variable is missing, you get a clear error at startup
instead of a cryptic KeyError buried inside a route handler.
"""

import os
import sys
from pathlib import Path

# Load .env file if it exists (pip install python-dotenv)
try:
    from dotenv import load_dotenv
    # Look for .env in the project root (one level above backend/)
    _env_path = Path(__file__).resolve().parent.parent / ".env"
    load_dotenv(dotenv_path=_env_path)
except ImportError:
    pass   # python-dotenv not installed; rely on actual environment variables


# ---------------------------------------------------------------------------
# Required variables — startup fails fast if any are missing
# ---------------------------------------------------------------------------
_REQUIRED = [
    "SUPABASE_URL",
    "SUPABASE_ANON_KEY",
    "SUPABASE_SERVICE_KEY",
]

_missing = [var for var in _REQUIRED if not os.environ.get(var)]
if _missing:
    print(
        "\n[SmartSense] Missing required environment variables:\n"
        + "\n".join(f"  ✗  {v}" for v in _missing)
        + "\n\nCopy .env.example → .env and fill in your Supabase credentials."
        + "\nGet them from: Supabase dashboard → Settings → API\n",
        file=sys.stderr,
    )
    sys.exit(1)


# ---------------------------------------------------------------------------
# Supabase
# ---------------------------------------------------------------------------
SUPABASE_URL         = os.environ["SUPABASE_URL"]
SUPABASE_ANON_KEY    = os.environ["SUPABASE_ANON_KEY"]
SUPABASE_SERVICE_KEY = os.environ["SUPABASE_SERVICE_KEY"]

# Found at: Supabase dashboard → Settings → API → JWT Settings → JWT Secret

# ---------------------------------------------------------------------------
# Gemini (optional — coping suggestions fall back to static text without it)
# ---------------------------------------------------------------------------
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")

# ---------------------------------------------------------------------------
# CORS — which origins are allowed to call this API
# In dev: Vite (5173) and CRA (3000). In prod: your deployed frontend URL.
# ---------------------------------------------------------------------------
_origins_raw = os.environ.get(
    "ALLOWED_ORIGINS",
    "http://localhost:5173,http://localhost:3000",
)
ALLOWED_ORIGINS: list[str] = [o.strip() for o in _origins_raw.split(",") if o.strip()]

# ---------------------------------------------------------------------------
# Rate limiting (simple in-memory, good enough for a personal/small-team app)
# ---------------------------------------------------------------------------
# Max /analyze calls per user per minute
ANALYZE_RATE_LIMIT = int(os.environ.get("ANALYZE_RATE_LIMIT", "10"))

# ---------------------------------------------------------------------------
# File size limits
# ---------------------------------------------------------------------------
# Max WAV upload size in bytes (default 10 MB — a 3-second 22050 Hz 16-bit
# WAV is ~132 KB, so 10 MB gives enormous headroom for any encoding overhead)
MAX_AUDIO_BYTES = int(os.environ.get("MAX_AUDIO_BYTES", str(10 * 1024 * 1024)))

# Max text length accepted by /analyze (chars)
MAX_TEXT_LENGTH = int(os.environ.get("MAX_TEXT_LENGTH", "5000"))
