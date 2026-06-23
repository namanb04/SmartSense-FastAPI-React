"""
db.py — Supabase database operations for SmartSense.

All reads and writes go through this module.
Routes never call supabase_admin directly — they call functions here.

Why a separate file:
  - history router and analysis router both need save_history_row
  - single place to swap Supabase for another DB later if needed
  - easy to mock in tests (mock this module, not supabase internals)
"""

import logging
import uuid
from datetime import datetime, timezone

from supabase import Client, create_client

from .config import SUPABASE_SERVICE_KEY, SUPABASE_URL
from .schemas import HistoryEntry, HistoryStats

log = logging.getLogger("smartsense.db")

# ---------------------------------------------------------------------------
# Client
# ---------------------------------------------------------------------------
# Service role key bypasses RLS for server-side writes.
# user_id column on every row + RLS SELECT policies protect reads.
# We create this once at module import — it's a lightweight HTTP client,
# not a persistent connection.
# ---------------------------------------------------------------------------
supabase: Client = create_client(SUPABASE_URL, SUPABASE_SERVICE_KEY)


# ---------------------------------------------------------------------------
# History writes
# ---------------------------------------------------------------------------

def save_history_row(
    user_id:     str,
    input_text:  str,
    mode:        str,
    stress_prob: float,
    level:       str,
    fusion_mode: str,
) -> None:
    """
    Insert one row into the `history` table.

    Called from analysis.py after every successful /analyze.
    Non-fatal — if this fails, the analysis result is still returned to React.

    input_text is capped at 500 chars to match the Streamlit app's behaviour.
    """
    row = {
        "id":          str(uuid.uuid4()),
        "user_id":     user_id,
        "created_at":  datetime.now(timezone.utc).isoformat(),
        "input_text":  input_text[:500],
        "mode":        mode,
        "stress_prob": round(stress_prob, 2),
        "level":       level,
        "fusion_mode": fusion_mode,
    }
    try:
        supabase.table("history").insert(row).execute()
    except Exception as exc:
        log.error("save_history_row failed (non-fatal): %s", exc)


# ---------------------------------------------------------------------------
# History reads
# ---------------------------------------------------------------------------

def fetch_history(
    user_id:    str,
    start_date: str | None,
    end_date:   str | None,
    limit:      int,
) -> list[HistoryEntry]:
    """
    Returns the user's history rows, newest first.

    start_date / end_date are ISO date strings "YYYY-MM-DD" (optional).
    limit is capped at 500 by the caller.

    Raises on Supabase error — caller (route) wraps in HTTPException.
    """
    query = (
        supabase
        .table("history")
        .select("id, created_at, input_text, mode, stress_prob, level, fusion_mode")
        .eq("user_id", user_id)
        .order("created_at", desc=True)
        .limit(limit)
    )
    if start_date:
        query = query.gte("created_at", f"{start_date}T00:00:00+00:00")
    if end_date:
        query = query.lte("created_at", f"{end_date}T23:59:59+00:00")

    response = query.execute()
    return [HistoryEntry(**row) for row in response.data]


def fetch_history_stats(user_id: str) -> HistoryStats:
    """
    Computes the four summary metric values for the history dashboard.
    Fetches all rows (stress_prob, level, mode) and aggregates in Python.

    Returns a HistoryStats with zeroed values if user has no history yet.
    Raises on Supabase error — caller wraps in HTTPException.
    """
    response = (
        supabase
        .table("history")
        .select("stress_prob, level, mode")
        .eq("user_id", user_id)
        .execute()
    )
    rows = response.data

    if not rows:
        return HistoryStats(
            total_analyses=0,
            avg_stress_pct=0.0,
            most_common_level="—",
            voice_pct=0.0,
        )

    total        = len(rows)
    avg_stress   = sum(r["stress_prob"] for r in rows) / total
    level_counts: dict[str, int] = {}
    voice_count  = 0

    for r in rows:
        level_counts[r["level"]] = level_counts.get(r["level"], 0) + 1
        if r["mode"] == "voice":
            voice_count += 1

    return HistoryStats(
        total_analyses=total,
        avg_stress_pct=round(avg_stress, 1),
        most_common_level=max(level_counts, key=level_counts.get),
        voice_pct=round(voice_count / total * 100, 1),
    )


# ---------------------------------------------------------------------------
# History deletes
# ---------------------------------------------------------------------------

def delete_all_history(user_id: str) -> int:
    """
    Deletes all history rows for the user.
    Returns the number of rows deleted.
    Raises on Supabase error — caller wraps in HTTPException.
    """
    response = (
        supabase
        .table("history")
        .delete()
        .eq("user_id", user_id)
        .execute()
    )
    return len(response.data) if response.data else 0


def delete_history_entry(user_id: str, entry_id: str) -> None:
    """
    Deletes a single history entry.
    The double .eq() (id + user_id) means a user can never delete
    another user's row even if they know its UUID.
    Raises on Supabase error — caller wraps in HTTPException.
    """
    supabase.table("history").delete()\
        .eq("id", entry_id)\
        .eq("user_id", user_id)\
        .execute()
