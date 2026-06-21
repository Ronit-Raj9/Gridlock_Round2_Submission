"""LiteLLM SDK wrapper — direct provider API keys."""
from __future__ import annotations

import os
from typing import Any

from backend.settings import settings


def _litellm_model() -> str:
    model = (settings.llm_model or "gpt-4o-mini").strip()
    if "/" in model:
        return model
    provider = (settings.llm_provider or "openai").lower()
    prefixes = {
        "openai": "openai",
        "anthropic": "anthropic",
        "google": "gemini",
        "gemini": "gemini",
    }
    return f"{prefixes.get(provider, provider)}/{model}"


def _auth_kwargs() -> dict[str, Any] | None:
    provider = (settings.llm_provider or "openai").lower()
    if provider == "openai":
        key = settings.openai_api_key or os.environ.get("OPENAI_API_KEY")
        return {"api_key": key} if key else None
    if provider == "anthropic":
        key = settings.anthropic_api_key or os.environ.get("ANTHROPIC_API_KEY")
        return {"api_key": key} if key else None
    if provider in ("google", "gemini"):
        key = (
            settings.google_api_key
            or os.environ.get("GOOGLE_API_KEY")
            or os.environ.get("GEMINI_API_KEY")
        )
        return {"api_key": key} if key else None
    return None


def complete(
    messages: list[dict],
    *,
    temperature: float = 0.2,
    max_tokens: int = 800,
) -> str | None:
    """Call litellm.completion; return text or None on any failure."""
    if not settings.llm_ready:
        return None
    auth = _auth_kwargs()
    if not auth:
        return None
    try:
        import litellm

        litellm.drop_params = True
        resp = litellm.completion(
            model=_litellm_model(),
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            timeout=settings.llm_timeout_s,
            **auth,
        )
        text = (resp.choices[0].message.content or "").strip()
        return text or None
    except Exception:  # noqa: BLE001
        return None