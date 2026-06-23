"""
routers/history.py — /history endpoints.

GET    /history         — fetch user's history with optional date filter
GET    /history/stats   — aggregated stats for the dashboard cards
DELETE /history         — delete all rows (danger zone button)
DELETE /history/{id}    — delete a single entry
"""

import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status

from ..db import (
    delete_all_history,
    delete_history_entry,
    fetch_history,
    fetch_history_stats,
)
from ..dependencies import get_current_user
from ..schemas import DeleteAllResponse, HistoryEntry, HistoryStats

log = logging.getLogger("smartsense.history")

router = APIRouter(prefix="/history", tags=["history"])


@router.get("", response_model=list[HistoryEntry])
def get_history(
    start_date: Optional[str] = None,   # "YYYY-MM-DD"
    end_date:   Optional[str] = None,
    limit:      int = 200,
    user: dict = Depends(get_current_user),
):
    """
    Returns the authenticated user's analysis history, newest first.

    Optional query params:
        start_date  — ISO date string, e.g. "2025-01-01"  (inclusive)
        end_date    — ISO date string, e.g. "2025-12-31"  (inclusive)
        limit       — max rows to return, default 200, hard cap 500

    Supabase RLS (user_id = auth.uid()) is the primary access control.
    The .eq("user_id") in db.py is defence-in-depth on top of that.

    Example React call:
        const res = await fetch("/history?start_date=2025-01-01&limit=50", {
            headers: { Authorization: "Bearer " + jwt }
        })
        const entries = await res.json()  // HistoryEntry[]
    """
    limit = min(limit, 500)
    try:
        return fetch_history(user["sub"], start_date, end_date, limit)
    except Exception as exc:
        log.error("History fetch failed: %s", exc, exc_info=True)
        raise HTTPException(500, f"Failed to fetch history: {exc}")


@router.get("/stats", response_model=HistoryStats)
def get_history_stats(user: dict = Depends(get_current_user)):
    """
    Returns aggregated stats for the four summary cards in history dashboard:
        - total_analyses
        - avg_stress_pct
        - most_common_level
        - voice_pct  (% of analyses that used voice mode)

    Example React call:
        const res = await fetch("/history/stats", {
            headers: { Authorization: "Bearer " + jwt }
        })
        const stats = await res.json()  // HistoryStats
    """
    try:
        return fetch_history_stats(user["sub"])
    except Exception as exc:
        log.error("History stats failed: %s", exc, exc_info=True)
        raise HTTPException(500, f"Failed to fetch stats: {exc}")


@router.delete("", response_model=DeleteAllResponse)
def delete_all(user: dict = Depends(get_current_user)):
    """
    Deletes ALL history rows for the authenticated user.
    Mirrors the 'Danger zone: delete all history' button in pages/history.py.

    Example React call:
        await fetch("/history", {
            method: "DELETE",
            headers: { Authorization: "Bearer " + jwt }
        })
    """
    try:
        deleted = delete_all_history(user["sub"])
        log.info("Deleted %d rows for user %.8s", deleted, user["sub"])
        return DeleteAllResponse(deleted_count=deleted)
    except Exception as exc:
        log.error("History delete-all failed: %s", exc, exc_info=True)
        raise HTTPException(500, f"Failed to delete history: {exc}")


@router.delete("/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_entry(
    entry_id: str,
    user: dict = Depends(get_current_user),
):
    """
    Deletes a single history entry by ID.
    The double .eq() in db.py (id + user_id) ensures a user can never
    delete another user's row even if they somehow know its UUID.

    Returns 204 No Content on success (no response body).
    """
    try:
        delete_history_entry(user["sub"], entry_id)
    except Exception as exc:
        log.error("History delete-entry failed: %s", exc, exc_info=True)
        raise HTTPException(500, f"Failed to delete entry {entry_id}: {exc}")
