"""
routers/analysis.py — /analyze and /suggestions endpoints.

POST /analyze   — the core ML inference route
POST /suggestions — re-fetch Gemini suggestions without re-running models
"""

import asyncio
import logging
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status

from ..config import MAX_AUDIO_BYTES, MAX_TEXT_LENGTH
from ..db import save_history_row
from ..dependencies import check_rate_limit, get_current_user, get_optional_user, require_models
from ..models import extract_word_contributions, run_voice_inference
from ..schemas import (
    AnalyzeResponse,
    SuggestionsRequest,
    SuggestionsResponse,
    TextResult,
    VoiceResult,
    WordToken,
)

# models.py already inserted streamlit_app/ into sys.path at import time,
# so these imports work without any path manipulation here.
from ..predictor          import predict
from ..fusion             import fuse_predictions
from ..coping_suggestions import get_coping_suggestions

log = logging.getLogger("smartsense.analysis")

router = APIRouter(tags=["analysis"])


# ---------------------------------------------------------------------------
# POST /analyze
# ---------------------------------------------------------------------------

@router.post("/analyze", response_model=AnalyzeResponse)
async def analyze(
    text:   str                  = Form(...,  description="Transcript or typed text"),
    mode:   str                  = Form("text", description="'text' or 'voice'"),
    audio:  Optional[UploadFile] = File(
        None,
        description=(
            "Raw WAV file. The React mic pipeline records WebM, converts it to WAV "
            "in-browser (same JS as voice_component.py), then sends it here as "
            "multipart binary. Omit for text-only analysis."
        ),
    ),
    user:   Optional[dict]  = Depends(get_optional_user),
    models: tuple = Depends(require_models),
    _:      None  = Depends(check_rate_limit),
):
    """
    Core analysis endpoint. Replicates the full app.py analysis block:

        1. predict(text, tokenizer, bert)       → text_result
        2. run_voice_inference(wav_bytes)        → voice_result  [if audio present]
        3. fuse_predictions(text, voice)         → fused
        4. extract_word_contributions(...)       → word_contributions
        5. get_coping_suggestions(text, level)   → suggestions
        6. save_history_row(...)                 → Supabase insert
        7. return AnalyzeResponse

    The React frontend sends this as multipart/form-data:

        const fd = new FormData()
        fd.append("text", transcript)
        fd.append("mode", "voice")
        fd.append("audio", wavBlob, "recording.wav")   // only when mic was used
        fetch("/analyze", { method: "POST", body: fd,
                            headers: { Authorization: "Bearer " + jwt } })
    """
    tokenizer, bert_model, voice_model = models

    # ── Input validation ──────────────────────────────────────────────────
    if not text or not text.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="'text' field must not be empty.",
        )
    if len(text) > MAX_TEXT_LENGTH:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Text exceeds maximum length of {MAX_TEXT_LENGTH} characters.",
        )
    if mode not in ("text", "voice"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="'mode' must be 'text' or 'voice'.",
        )

    clean_text = text.strip()

    # ── Step 1: Text model ────────────────────────────────────────────────
    # predict(text, tokenizer, model) — exact signature from predictor.py
    # This is CPU/GPU-bound so we offload to a thread to avoid blocking
    # the async event loop (which would freeze other concurrent requests).
    log.info("Text inference for user %.8s (mode=%s)", user["sub"], mode)
    try:
        loop = asyncio.get_running_loop()
        text_result: dict = await loop.run_in_executor(
            None, predict, clean_text, tokenizer, bert_model
        )
        # Returns: {stress_prob: float, no_stress_prob: float, level: str, color: str}
    except Exception as exc:
        log.error("Text inference failed: %s", exc, exc_info=True)
        raise HTTPException(500, f"Text model error: {exc}")

    # ── Step 2: Voice model (optional) ───────────────────────────────────
    # Mirrors app.py: only runs if mode==Voice, audio is present, model loaded.
    voice_result: Optional[dict] = None

    if audio is not None and voice_model is not None:
        try:
            wav_bytes = await audio.read()

            if not wav_bytes:
                log.warning("Audio field present but empty — skipping voice inference")
            elif len(wav_bytes) > MAX_AUDIO_BYTES:
                log.warning(
                    "Audio too large (%d bytes > %d limit) — skipping",
                    len(wav_bytes), MAX_AUDIO_BYTES,
                )
            else:
                # run_voice_inference is CPU/GPU-bound — offload to thread
                voice_result = await loop.run_in_executor(
                    None, run_voice_inference, wav_bytes
                )
                log.info(
                    "Voice inference: %s (level=%s)",
                    voice_result["label"], voice_result["stress_level"],
                )
        except (RuntimeError, ValueError) as exc:
            log.warning("Voice inference skipped: %s", exc)
        except Exception as exc:
            # Non-fatal — mirrors app.py's st.warning + text-only fallback
            log.warning("Voice inference failed — text_only fallback: %s", exc)
            voice_result = None

    elif audio is not None and voice_model is None:
        log.warning("Audio uploaded but voice model not loaded — text_only fallback")

    # ── Step 3: Fusion ────────────────────────────────────────────────────
    # fuse_predictions(text_result, voice_result) — exact signature from fusion.py
    # voice_result=None → text_only mode, text result passed through unchanged
    try:
        fused: dict = fuse_predictions(text_result, voice_result)
        # Returns: {stress_prob, no_stress_prob, level, color,
        #           fusion_mode, text_prob, voice_prob}
    except Exception as exc:
        log.error("Fusion failed: %s", exc, exc_info=True)
        # Graceful degradation — treat as text-only
        fused = {
            **text_result,
            "fusion_mode": "text_only",
            "text_prob":   text_result["stress_prob"],
            "voice_prob":  None,
        }

    final_level    = fused["level"]
    stress_prob    = fused["stress_prob"]
    no_stress_prob = fused["no_stress_prob"]
    final_color    = fused["color"]
    fusion_mode    = fused["fusion_mode"]
    text_prob      = fused["text_prob"]
    voice_prob     = fused.get("voice_prob")   # None in text-only mode

    # ── Step 4: Word contributions ────────────────────────────────────────
    # Offloaded to thread — attention computation is CPU-bound
    word_contributions: Optional[list[dict]] = await loop.run_in_executor(
        None, extract_word_contributions, clean_text, tokenizer, bert_model
    )

    # ── Step 5: Coping suggestions ────────────────────────────────────────
    # get_coping_suggestions(user_text, stress_level) — exact signature
    # For Low → returns static list with used_ai=False (no Gemini call)
    # For Moderate/High → calls Gemini 2.5 Flash
    suggestions:         list[str] = []
    suggestions_used_ai: bool      = False
    try:
        # Gemini call is I/O-bound — offload to thread (uses requests internally)
        suggestions, suggestions_used_ai = await loop.run_in_executor(
            None, get_coping_suggestions, clean_text, final_level
        )
    except Exception as exc:
        log.warning("Coping suggestions failed (non-fatal): %s", exc)

    # ── Step 6: Save history ──────────────────────────────────────────────
    # Non-fatal — result is still returned if this fails
    await loop.run_in_executor(
        None,
        save_history_row,
        user["sub"],
        clean_text,
        mode,
        stress_prob,
        final_level,
        fusion_mode,
    )

    # ── Step 7: Return ────────────────────────────────────────────────────
    return AnalyzeResponse(
        level=final_level,
        stress_prob=stress_prob,
        no_stress_prob=no_stress_prob,
        color=final_color,
        fusion_mode=fusion_mode,
        text_prob=text_prob,
        voice_prob=voice_prob,
        text_result=TextResult(**text_result),
        voice_result=VoiceResult(**voice_result) if voice_result else None,
        word_contributions=(
            [WordToken(**w) for w in word_contributions]
            if word_contributions else None
        ),
        coping_suggestions=suggestions if suggestions else None,
        suggestions_used_ai=suggestions_used_ai,
    )


# ---------------------------------------------------------------------------
# POST /suggestions
# ---------------------------------------------------------------------------

@router.post("/suggestions", response_model=SuggestionsResponse)
async def refresh_suggestions(
    body: SuggestionsRequest,
    user: dict = Depends(get_current_user),
):
    """
    Re-fetches Gemini coping suggestions without re-running ML models.
    Useful for a 'Refresh suggestions' button in React UI.

    Calls get_coping_suggestions(text, level) — identical to /analyze step 5.
    Returns empty list for level=Low (React handles static copy client-side).
    """
    try:
        loop = asyncio.get_running_loop()
        suggestions, used_ai = await loop.run_in_executor(
            None, get_coping_suggestions, body.text, body.level
        )
        return SuggestionsResponse(suggestions=suggestions, used_ai=used_ai)
    except Exception as exc:
        log.error("Suggestions refresh failed: %s", exc, exc_info=True)
        raise HTTPException(502, f"Gemini API error: {exc}")
