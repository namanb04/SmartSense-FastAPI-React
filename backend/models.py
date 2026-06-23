"""
models.py — ML model registry for SmartSense FastAPI backend.

Owns three things:
  1. The global model variables (_tokenizer, _bert_model, _voice_model)
  2. load_all_models() — called once at startup via lifespan in main.py
  3. Audio inference helpers (_extract_mfcc, run_voice_inference)
     copied verbatim from app.py so behaviour is identical to Streamlit

Everything that touches a model lives here. Routes never import torch directly.
"""

import logging
import os
import sys
import tempfile
import types
import unittest.mock
from pathlib import Path
from typing import Optional

import librosa
import numpy as np
import torch

log = logging.getLogger("smartsense.models")

# ---------------------------------------------------------------------------
# Path bootstrap — import from streamlit_app/ without installing it
# ---------------------------------------------------------------------------
ROOT          = Path(__file__).resolve().parent.parent   # smartsense/
STREAMLIT_APP = ROOT / "streamlit_app"
if str(STREAMLIT_APP) not in sys.path:
    sys.path.insert(0, str(STREAMLIT_APP))

# ---------------------------------------------------------------------------
# Streamlit stub
# ---------------------------------------------------------------------------
# model_loader.py uses @st.cache_resource (decorator) and st.spinner (context
# manager inside download_model). Both are harmless outside Streamlit when
# stubbed. coping_suggestions.py reads st.secrets.get("GEMINI_API_KEY") —
# we redirect that to os.environ so the .env value reaches it.
# ---------------------------------------------------------------------------

def cache_resource_stub(func=None, **kwargs):
    if func is None:
        # @st.cache_resource(...)
        return lambda f: f
    # @st.cache_resource
    return func

_st_stub = types.ModuleType("streamlit")
_st_stub.cache_resource = cache_resource_stub      # no-op decorator
_st_stub.spinner        = unittest.mock.MagicMock()              # context manager
_st_stub.warning        = lambda msg: log.warning("(st.warning) %s", msg)
_st_stub.secrets        = type("_Secrets", (), {
    "get": staticmethod(lambda key, default=None: os.environ.get(key, default))
})()
sys.modules.setdefault("streamlit", _st_stub)

# ---------------------------------------------------------------------------
# Import your existing modules — zero changes to those files
# ---------------------------------------------------------------------------
from .model_loader import VoiceStressCNN, load_text_model, load_voice_model   # noqa: E402

# ---------------------------------------------------------------------------
# Device
# ---------------------------------------------------------------------------
DEVICE        = torch.device("cuda" if torch.cuda.is_available() else "cpu")
USE_AMP       = DEVICE.type == "cuda"
STRESS_LABELS = {0: "Low", 1: "Moderate", 2: "High"}

# ---------------------------------------------------------------------------
# Global model registry
# These are module-level variables so require_models() in dependencies.py
# can import and inspect them directly. They start as None and are populated
# by load_all_models() during the FastAPI lifespan startup event.
# ---------------------------------------------------------------------------
_tokenizer:  Optional[object] = None
_bert_model: Optional[object] = None
_voice_model: Optional[VoiceStressCNN] = None


# ---------------------------------------------------------------------------
# Loader — called once at startup (offloaded to a thread in main.py
# so it doesn't block the async event loop during the 30-60 s BERT load)
# ---------------------------------------------------------------------------

def load_all_models() -> None:
    """
    Loads BERT text model and VoiceStressCNN into the global registry.
    Designed to be called from asyncio.get_event_loop().run_in_executor()
    inside the FastAPI lifespan so the 30-60 s load doesn't block the loop.

    On first run, model_loader.py downloads the .pt files from Google Drive
    (~440 MB total). Subsequent runs load from disk in a few seconds.

    Failures are non-fatal:
      - BERT failure  → _bert_model stays None → /analyze returns 503
      - Voice failure → _voice_model stays None → text-only fallback
    """
    global _tokenizer, _bert_model, _voice_model

    # ── BERT ─────────────────────────────────────────────────────────────
    try:
        log.info("Loading BERT text model…")
        _tokenizer, _bert_model = load_text_model()
        log.info("✓ BERT loaded on %s", DEVICE)
    except Exception as exc:
        log.error("✗ BERT failed to load: %s", exc, exc_info=True)

    # ── VoiceStressCNN ────────────────────────────────────────────────────
    try:
        log.info("Loading VoiceStressCNN…")
        _voice_model = load_voice_model()
        if _voice_model is not None:
            log.info("✓ Voice CNN loaded on %s", DEVICE)
        else:
            log.warning("Voice model returned None — voice inference disabled")
    except Exception as exc:
        log.warning("✗ Voice model failed: %s — running text-only", exc)
        _voice_model = None


def unload_all_models() -> None:
    """Called on shutdown to release GPU/CPU memory."""
    global _tokenizer, _bert_model, _voice_model
    _tokenizer   = None
    _bert_model  = None
    _voice_model = None
    log.info("Models unloaded")


# ---------------------------------------------------------------------------
# Audio inference helpers — verbatim from app.py
# Must match training pipeline exactly (sr, max_len, n_mfcc, normalisation)
# ---------------------------------------------------------------------------

def _extract_mfcc(file_path: str) -> np.ndarray:
    """
    Loads a WAV file and extracts 40 MFCCs — identical to app.py.

    Parameters match the training notebook exactly:
      sr=22050, mono, pad/trim to 3 s, n_mfcc=40, n_fft=2048, hop=512
    Z-score normalised per clip: (mfcc - mean) / (std + 1e-8)
    Output shape: (1, 40, T) — single channel, ready for VoiceStressCNN.
    """
    sr      = 22050
    max_len = sr * 3        # exactly 3 seconds
    y, _    = librosa.load(file_path, sr=sr, mono=True)

    if len(y) < max_len:
        y = np.pad(y, (0, max_len - len(y)))
    else:
        y = y[:max_len]

    mfcc = librosa.feature.mfcc(y=y, sr=sr, n_mfcc=40, n_fft=2048, hop_length=512)
    mfcc = (mfcc - mfcc.mean()) / (mfcc.std() + 1e-8)
    return mfcc[np.newaxis, :, :].astype(np.float32)


def run_voice_inference(wav_bytes: bytes) -> dict:
    """
    Full voice inference pipeline: raw WAV bytes → stress prediction dict.

    Writes bytes to a temp file (same pattern as app.py), extracts MFCCs,
    runs VoiceStressCNN, returns the same dict shape as app.py:
        {
            "label":         "High",
            "stress_level":  2,
            "probabilities": {"Low": 0.05, "Moderate": 0.15, "High": 0.80}
        }

    Raises RuntimeError if voice model is not loaded.
    Raises ValueError if wav_bytes is empty.
    All other exceptions propagate to the caller (route handles them).
    """
    if _voice_model is None:
        raise RuntimeError("Voice model is not loaded")
    if not wav_bytes:
        raise ValueError("wav_bytes is empty")

    # Write to temp file — same pattern as app.py's tempfile.NamedTemporaryFile block
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        tmp.write(wav_bytes)
        tmp_path = tmp.name

    try:
        feats  = _extract_mfcc(tmp_path)
        tensor = torch.tensor(feats).unsqueeze(0).to(DEVICE)

        with torch.no_grad():
            with torch.amp.autocast("cuda", enabled=USE_AMP):
                logits = _voice_model(tensor)
            probs = torch.softmax(logits, dim=1).squeeze().cpu().numpy()

        stress_level = int(probs.argmax())
        return {
            "label"        : STRESS_LABELS[stress_level],
            "stress_level" : stress_level,
            "probabilities": {
                "Low"     : float(probs[0]),
                "Moderate": float(probs[1]),
                "High"    : float(probs[2]),
            },
        }
    finally:
        os.unlink(tmp_path)   # always clean up, even if inference crashes


# ---------------------------------------------------------------------------
# Word contribution extractor
# ---------------------------------------------------------------------------
# charts.py already has the full attention-masking logic in
# word_contribution_chart(). Rather than duplicating it, we call that
# function and pull the bar data back out of the Plotly figure.
# React then renders its own chart from the raw numbers.
# ---------------------------------------------------------------------------

def extract_word_contributions(
    text: str, tokenizer, bert_model
) -> Optional[list[dict]]:
    """
    Returns [{token, score, color}, ...] by reusing charts.word_contribution_chart().

    color is "#e74c3c" (stress-contributing) or "#2ecc71" (calm-contributing),
    same as charts.py — React uses these directly for bar colouring.
    Returns None if the chart function returns None (e.g. text too short,
    empty attentions, or any internal error).
    """
    try:
        # Import here to avoid pulling Plotly into the module namespace globally
        from .charts import word_contribution_chart   # noqa: PLC0415

        fig = word_contribution_chart(text, tokenizer, bert_model)
        if fig is None:
            return None

        # charts.py builds go.Bar with:
        #   trace.y = word list, trace.x = score list, trace.marker.color = color list
        trace  = fig.data[0]
        words  = list(trace.y)
        scores = list(trace.x)
        colors = (
            list(trace.marker.color)
            if trace.marker and trace.marker.color
            else []
        )

        return [
            {
                "token": word,
                "score": round(float(score), 6),
                "color": colors[i] if i < len(colors) else "#888888",
            }
            for i, (word, score) in enumerate(zip(words, scores))
        ]

    except Exception as exc:
        log.warning("Word contributions failed (non-fatal): %s", exc)
        return None
