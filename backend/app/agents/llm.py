"""Multi-provider LLM factory (Groq, OpenAI, Gemini) with safe JSON parsing."""

from __future__ import annotations

import json
import re
from typing import Any

from app.core.config import get_settings
from app.core.logging import logger


def build_chat_model(provider_override: str | None = None, temperature: float = 0.25) -> tuple[Any | None, str, str]:
    """Return (llm_instance_or_None, provider_name, model_name)."""
    settings = get_settings()
    choice = (provider_override or settings.llm_provider or "auto").lower()

    if choice == "fallback":
        return None, "live-web-editorial", "dispatchos-extractive-synthesizer-v2"

    def try_groq() -> tuple[Any, str, str] | None:
        if not settings.groq_api_key.strip():
            return None
        try:
            from langchain_groq import ChatGroq

            model = ChatGroq(
                model=settings.groq_model,
                api_key=settings.groq_api_key.strip(),
                temperature=temperature,
                timeout=45,
                max_retries=2,
            )
            return model, "groq", settings.groq_model
        except Exception as exc:
            logger.warning(f"Could not initialize Groq model: {exc}")
            return None

    def try_openai() -> tuple[Any, str, str] | None:
        if not settings.openai_api_key.strip():
            return None
        try:
            from langchain_openai import ChatOpenAI

            model = ChatOpenAI(
                model=settings.openai_model,
                api_key=settings.openai_api_key.strip(),
                temperature=temperature,
                timeout=45,
                max_retries=2,
            )
            return model, "openai", settings.openai_model
        except Exception as exc:
            logger.warning(f"Could not initialize OpenAI model: {exc}")
            return None

    def try_gemini() -> tuple[Any, str, str] | None:
        if not settings.gemini_api_key.strip():
            return None
        try:
            from langchain_google_genai import ChatGoogleGenerativeAI

            model = ChatGoogleGenerativeAI(
                model=settings.gemini_model,
                google_api_key=settings.gemini_api_key.strip(),
                temperature=temperature,
            )
            return model, "gemini", settings.gemini_model
        except Exception as exc:
            logger.warning(f"Could not initialize Gemini model: {exc}")
            return None

    if choice == "groq":
        return try_groq() or (None, "live-web-editorial", "dispatchos-extractive-synthesizer-v2")
    if choice == "openai":
        return try_openai() or (None, "live-web-editorial", "dispatchos-extractive-synthesizer-v2")
    if choice == "gemini":
        return try_gemini() or (None, "live-web-editorial", "dispatchos-extractive-synthesizer-v2")

    # Auto mode: Groq -> OpenAI -> Gemini -> Live Web Editorial Synthesizer
    for loader in (try_groq, try_openai, try_gemini):
        loaded = loader()
        if loaded:
            return loaded

    return None, "live-web-editorial", "dispatchos-extractive-synthesizer-v2"


def extract_json_object(raw_text: str) -> dict[str, Any] | None:
    """Robustly parse a JSON object from raw LLM output (handles fenced code blocks)."""
    if not raw_text:
        return None
    cleaned = raw_text.strip()
    fence = re.search(r"```(?:json)?\s*(\{[\s\S]*?\})\s*```", cleaned)
    if fence:
        cleaned = fence.group(1)
    else:
        brace_start = cleaned.find("{")
        brace_end = cleaned.rfind("}")
        if brace_start != -1 and brace_end > brace_start:
            cleaned = cleaned[brace_start : brace_end + 1]
    try:
        data = json.loads(cleaned)
        return data if isinstance(data, dict) else None
    except json.JSONDecodeError:
        return None
