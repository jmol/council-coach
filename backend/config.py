"""Configuration for Council Coach.

All model choices live here so they can be swapped without touching logic.
Model IDs are OpenRouter identifiers. Keep the lens models from different
providers: model diversity is what makes peer review catch errors.
"""

import os
from typing import Dict, List
from dotenv import load_dotenv

load_dotenv()

# --- OpenRouter ---
OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY", "")
OPENROUTER_API_URL = "https://openrouter.ai/api/v1/chat/completions"

# --- Models ---
# The coach model speaks to the user in normal (single-voice) mode.
COACH_MODEL = os.environ.get("COACH_MODEL", "anthropic/claude-sonnet-4.6")

# The chair synthesizes council output (live "deep" mode + reflection merge).
# Spend budget here: it writes what the user reads and what the brain stores.
CHAIR_MODEL = os.environ.get("CHAIR_MODEL", "anthropic/claude-opus-4.7")

# One model per lens. Override per lens via env, e.g. LENS_MODEL_GROW=...
LENS_MODELS: Dict[str, str] = {
    "grow": os.environ.get("LENS_MODEL_GROW", "google/gemini-3.1-flash-lite"),
    "solution_focused": os.environ.get("LENS_MODEL_SOLUTION_FOCUSED", "openai/gpt-5.5"),
    "act": os.environ.get("LENS_MODEL_ACT", "anthropic/claude-sonnet-4.6"),
    "challenger": os.environ.get("LENS_MODEL_CHALLENGER", "x-ai/grok-4.3"),
}

# How many recent session summaries go into the Brain Brief.
BRIEF_RECENT_SESSIONS = int(os.environ.get("BRIEF_RECENT_SESSIONS", "3"))

# --- PII anonymization (reused from LLMCouncil) ---
ANONYMIZER_ENABLED = os.environ.get("ANONYMIZER_ENABLED", "false").lower() == "true"
ANONYMIZER_ENTITIES: List[str] = [
    "PERSON", "EMAIL_ADDRESS", "PHONE_NUMBER", "CREDIT_CARD",
    "US_SSN", "IBAN_CODE", "LOCATION", "URL", "IP_ADDRESS", "ORGANIZATION",
]
ANONYMIZER_LANGUAGES = os.environ.get("ANONYMIZER_LANGUAGES", "en,de").split(",")
ANONYMIZER_SCORE_THRESHOLD = float(os.environ.get("ANONYMIZER_SCORE_THRESHOLD", "0.85"))

# --- Auth ---
SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-change-me")
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24 * 7
