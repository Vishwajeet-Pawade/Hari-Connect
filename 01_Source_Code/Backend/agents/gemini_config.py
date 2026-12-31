"""Centralized Gemini model configuration and ordered fallback candidates."""

import os
from typing import List, Optional

DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
DEFAULT_GEMINI_FALLBACK_MODEL = "gemini-3.5-flash"


def get_gemini_model() -> str:
    """Return GEMINI_MODEL from environment, falling back to DEFAULT_GEMINI_MODEL."""
    model = (os.getenv("GEMINI_MODEL") or "").strip()
    return model or DEFAULT_GEMINI_MODEL


def get_gemini_fallback_model() -> str:
    """Return GEMINI_FALLBACK_MODEL from environment (or DEFAULT_GEMINI_FALLBACK_MODEL if distinct)."""
    raw = (os.getenv("GEMINI_FALLBACK_MODEL") or "").strip()
    if raw:
        return raw
    primary = get_gemini_model()
    return DEFAULT_GEMINI_FALLBACK_MODEL if primary != DEFAULT_GEMINI_FALLBACK_MODEL else ""


def get_gemini_candidate_models(primary_model: Optional[str] = None) -> List[str]:
    """Build ordered, deduplicated Gemini candidate models: primary -> GEMINI_FALLBACK_MODEL -> default."""
    candidates: List[str] = []
    for m in (
        (primary_model or "").strip() or get_gemini_model(),
        get_gemini_fallback_model(),
        DEFAULT_GEMINI_MODEL,
    ):
        if m and m not in candidates:
            candidates.append(m)
    return candidates
