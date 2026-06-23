"""
coping_suggestions.py
Generates personalized coping suggestions using Gemini API.
Falls back to static suggestions if API fails.

FIX APPLIED:
  - GEMINI_API_KEY is now read lazily inside get_coping_suggestions()
    instead of at module import time. The module-level read was returning
    None because st.secrets.get() ran before the env var was available,
    and None was frozen into the module-level variable permanently.
  - Errors are now logged via the standard logging module so they appear
    in the uvicorn terminal instead of being silently swallowed.
"""

import logging
import os

import google.generativeai as genai

log = logging.getLogger("smartsense.suggestions")

# ── Static fallback suggestions ───────────────────────────────────────────────
STATIC_COPING = {
    "Low": [
        "✅ Keep up your current routine — consistency is key.",
        "🧘 Try 5 minutes of mindful breathing.",
        "📓 Journaling daily helps maintain low stress.",
    ],
    "Moderate": [
        "🌬️ Box breathing: inhale 4s, hold 4s, exhale 4s, hold 4s.",
        "🚶 A 15-minute walk can significantly reduce cortisol.",
        "📵 Take a short digital detox — step away from screens.",
        "💬 Talk to a friend about what's on your mind.",
    ],
    "High": [
        "😴 Prioritise sleep — aim for 7-8 hours tonight.",
        "✍️ Write down your top 3 stressors and one action for each.",
        "🫁 Try progressive muscle relaxation before bed.",
        "📵 Avoid caffeine and screens 2 hours before sleep.",
        "🆘 Consider speaking with a counsellor or mental health professional.",
    ],
}


# ── Prompt builder ────────────────────────────────────────────────────────────
def build_prompt(user_text: str, stress_level: str) -> str:
    return f"""
You are a supportive wellness assistant. A user has shared how they are feeling,
and an AI system has detected {stress_level} stress in their message.

User's message: "{user_text}"

Based on what they shared, provide exactly 4 brief, specific, and empathetic
wellness suggestions to help them manage their stress.

Important rules:
- Do NOT give any medical advice or diagnoses
- Do NOT suggest medications or clinical treatments
- Keep each suggestion to 1-2 sentences maximum
- Be warm, practical, and actionable
- Start each suggestion with a relevant emoji
- Base suggestions on what the user actually said, not generic advice
- Do not number the suggestions
- Return only the suggestions, no intro or outro text

Respond with exactly 4 suggestions, one per line.
""".strip()


# ── Main function ─────────────────────────────────────────────────────────────
def get_coping_suggestions(user_text: str, stress_level: str) -> tuple[list, bool]:
    """
    Returns (suggestions_list, used_ai).
    used_ai = True  → Gemini responded successfully.
    used_ai = False → static fallback was used (Gemini failed or level is Low).

    Only calls Gemini for Moderate and High stress.
    Low stress always uses static suggestions to save API quota.
    """
    if stress_level == "Low":
        return STATIC_COPING["Low"], False

    # ── Read the API key NOW (lazy read) ──────────────────────────────────
    # Do NOT read this at module level. The Streamlit stub reads from
    # os.environ at call time, but if this ran at import time the env var
    # may not be loaded yet, giving None permanently.
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()

    if not api_key:
        log.warning(
            "GEMINI_API_KEY is not set in environment — using static fallback. "
            "Add it to your .env file to enable AI-powered suggestions."
        )
        return STATIC_COPING[stress_level], False

    try:
        genai.configure(api_key=api_key)
        gemini_model = genai.GenerativeModel("gemini-2.5-flash")

        prompt   = build_prompt(user_text, stress_level)
        response = gemini_model.generate_content(prompt)
        raw_text = response.text.strip()

        suggestions = [
            line.strip()
            for line in raw_text.split("\n")
            if line.strip()
        ]

        if len(suggestions) < 2:
            raise ValueError(f"Too few suggestions returned: {suggestions!r}")

        log.info("Gemini returned %d suggestions for level=%s", len(suggestions), stress_level)
        return suggestions[:5], True

    except Exception as exc:
        # Log the FULL error so it appears in the uvicorn terminal
        log.warning(
            "Gemini API call failed (level=%s) — using static fallback. Error: %s",
            stress_level, exc,
        )
        return STATIC_COPING[stress_level], False