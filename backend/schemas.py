"""
schemas.py — Pydantic request and response models for SmartSense API.

All data shapes are defined here and imported by routers.
Having them in one file means:
  - React devs can read one file to understand every API contract
  - Changes to a shape are made in one place only
  - FastAPI auto-generates correct OpenAPI docs from these
"""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------

class AuthMeResponse(BaseModel):
    user_id: str
    email:   str


# ---------------------------------------------------------------------------
# Analysis — /analyze response and its nested pieces
# ---------------------------------------------------------------------------

class TextResult(BaseModel):
    """Raw output from predictor.predict() — the BERT text model."""
    stress_prob:    float   # 0–100
    no_stress_prob: float   # 0–100
    level:          str     # "Low" | "Moderate" | "High"
    color:          str     # hex e.g. "#e74c3c"


class VoiceResult(BaseModel):
    """Raw output from models.run_voice_inference() — the VoiceStressCNN."""
    label:         str
    stress_level:  int                  # 0=Low, 1=Moderate, 2=High
    probabilities: dict[str, float]     # {"Low": 0.x, "Moderate": 0.x, "High": 0.x}


class WordToken(BaseModel):
    """
    One word/token and its attention-based contribution to the stress prediction.
    color is "#e74c3c" (stress) or "#2ecc71" (calm) — same as charts.py uses.
    """
    token: str
    score: float   # normalised attention weight, negative = calm, positive = stress
    color: str


class AnalyzeResponse(BaseModel):
    """
    Full response from POST /analyze.
    Mirrors everything app.py displayed: gauge, confidence bars, badge,
    word chart, coping suggestions, and the fusion info bar.
    """
    # ── Fused final result ──────────────────────────────────────────────
    level:          str     # "Low" | "Moderate" | "High"
    stress_prob:    float   # 0–100 — drives the gauge
    no_stress_prob: float   # 0–100
    color:          str     # hex colour matching level
    fusion_mode:    str     # "text_only" | "multimodal"

    # ── Per-modal breakdown (for the info bar) ──────────────────────────
    # Matches what app.py shows: "Text: X% · Voice: Y% · Fused: Z%"
    text_prob:  float
    voice_prob: Optional[float] = None   # None when text-only

    # ── Rich output ─────────────────────────────────────────────────────
    text_result:         TextResult
    voice_result:        Optional[VoiceResult]     = None
    word_contributions:  Optional[list[WordToken]] = None
    coping_suggestions:  Optional[list[str]]       = None
    suggestions_used_ai: bool                      = False


# ---------------------------------------------------------------------------
# Coping suggestions — /suggestions
# ---------------------------------------------------------------------------

class SuggestionsRequest(BaseModel):
    text:  str = Field(..., min_length=1, max_length=2000)
    level: str = Field(..., pattern="^(Low|Moderate|High)$")


class SuggestionsResponse(BaseModel):
    suggestions: list[str]
    used_ai:     bool


# ---------------------------------------------------------------------------
# History — /history
# ---------------------------------------------------------------------------

class HistoryEntry(BaseModel):
    """One row from the history table — matches the Supabase schema exactly."""
    id:          str
    created_at:  datetime
    input_text:  str
    mode:        str        # "text" | "voice"
    stress_prob: float
    level:       str        # "Low" | "Moderate" | "High"
    fusion_mode: str        # "text_only" | "multimodal"


class HistoryStats(BaseModel):
    """
    Aggregated stats for the four summary metric cards in pages/history.py:
      total analyses | average stress % | most common level | % voice analyses
    """
    total_analyses:    int
    avg_stress_pct:    float
    most_common_level: str
    voice_pct:         float


class DeleteAllResponse(BaseModel):
    deleted_count: int
