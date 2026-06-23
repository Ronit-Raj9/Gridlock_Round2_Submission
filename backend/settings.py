"""Application settings (pydantic-settings).

Env-driven config, prefix ``PRAHARI_``. **Every integration is a feature flag,
default OFF** → the contest build runs fully offline (artifacts + template AI +
MapLibre + in-process cache). Flip any flag via env at any time; if a flag is ON
but its service/key is missing, the code degrades gracefully (never crashes).

Turn things on (examples):
    PRAHARI_ENABLE_VALKEY=true
    PRAHARI_ENABLE_DB=true        PRAHARI_DATABASE_URL=postgresql://prahari:prahari@localhost:5432/prahari
    PRAHARI_ENABLE_LLM=true       OPENAI_API_KEY=sk-...   (litellm Python SDK)
    PRAHARI_ENABLE_VOICE=true     PRAHARI_SARVAM_API_KEY=...
    PRAHARI_ENABLE_MAPPLS=true    PRAHARI_MAPPLS_REST_KEY=...
Turn off = set the flag back to false (or unset). Nothing else changes.
"""
from __future__ import annotations

import os
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND_ENV = Path(__file__).resolve().parent / ".env"


def _dotenv_get(key: str) -> str | None:
    """Read an unprefixed key from backend/.env (pydantic only loads PRAHARI_*)."""
    if not _BACKEND_ENV.is_file():
        return None
    for raw in _BACKEND_ENV.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, _, value = line.partition("=")
        if name.strip() != key:
            continue
        return value.strip().strip('"').strip("'") or None
    return None


def _resolve(key: str, current: str | None = None) -> str | None:
    return current or os.environ.get(key) or _dotenv_get(key)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="PRAHARI_",
        env_file=str(_BACKEND_ENV),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    env: str = "contest"

    # ----- feature flags (all default OFF; flip via env any time) -----
    enable_llm: bool = False
    enable_voice: bool = False
    enable_valkey: bool = False
    enable_db: bool = False
    enable_mappls: bool = False

    cors_origins: list[str] = ["*"]

    # ----- Valkey / redis (result cache) -----
    valkey_url: str = "redis://localhost:6379"

    # ----- PostgreSQL (PostGIS + TimescaleDB + pgvector) -----
    database_url: str = "postgresql://prahari:prahari@localhost:5432/prahari"
    db_min_pool: int = 1
    db_max_pool: int = 8

    # ----- LLM: litellm Python SDK (direct provider keys) -----
    llm_provider: str = "openai"                       # anthropic | google | openai
    llm_model: str = "gpt-4o-mini"
    llm_timeout_s: float = 30.0
    openai_api_key: str | None = None                 # direct OpenAI (litellm SDK, no proxy)
    anthropic_api_key: str | None = None              # direct Claude (no proxy)
    google_api_key: str | None = None                 # direct Gemini (no proxy)

    # ----- Sarvam (Saaras STT + Bulbul TTS) -----
    sarvam_api_key: str | None = None  # PRAHARI_SARVAM_API_KEY; falls back to SARVAM_API_KEY
    sarvam_base_url: str = "https://api.sarvam.ai"
    sarvam_stt_model: str = "saaras:v3"
    sarvam_tts_model: str = "bulbul:v3"
    sarvam_default_speaker: str = "shubh"

    # ----- Mappls (basemap is frontend; backend uses Distance Matrix for travel-time) -----
    mappls_rest_key: str | None = None
    mappls_token: str | None = None                   # alias for mappls_rest_key
    mappls_client_id: str | None = None
    mappls_client_secret: str | None = None
    mappls_base_url: str = "https://apis.mappls.com"

    def model_post_init(self, __context: object) -> None:
        # Accept common unprefixed env names (from shell or backend/.env).
        self.sarvam_api_key = _resolve("SARVAM_API_KEY", self.sarvam_api_key)
        self.openai_api_key = _resolve("OPENAI_API_KEY", self.openai_api_key)
        self.anthropic_api_key = _resolve("ANTHROPIC_API_KEY", self.anthropic_api_key)
        self.google_api_key = (
            _resolve("GOOGLE_API_KEY", self.google_api_key)
            or _resolve("GEMINI_API_KEY", None)
        )
        self.mappls_rest_key = (
            self.mappls_rest_key
            or self.mappls_token
            or _resolve("PRAHARI_MAPPLS_TOKEN", None)
            or _resolve("MAPPLS_REST_KEY", None)
        )
        self.mappls_token = self.mappls_rest_key
        # ml/ modules read os.environ directly (e.g. briefing.py).
        for key in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY"):
            if not os.environ.get(key):
                val = _dotenv_get(key)
                if val:
                    os.environ[key] = val

    # ----- readiness: flag ON *and* the needed key/url present -----
    @property
    def voice_ready(self) -> bool:
        """True when voice is enabled and a Sarvam key is present (PRAHARI_SARVAM_API_KEY or SARVAM_API_KEY)."""
        return bool(self.enable_voice and self.sarvam_api_key)

    @property
    def llm_ready(self) -> bool:
        if not self.enable_llm:
            return False
        provider = (self.llm_provider or "openai").lower()
        if provider == "openai":
            return bool(self.openai_api_key)
        if provider == "anthropic":
            return bool(self.anthropic_api_key)
        if provider in ("google", "gemini"):
            return bool(self.google_api_key)
        return False

    @property
    def db_ready(self) -> bool:
        return bool(self.enable_db and self.database_url)

    @property
    def mappls_ready(self) -> bool:
        return bool(self.enable_mappls and (self.mappls_token or self.mappls_rest_key or self.mappls_client_id))


# Singleton — import this everywhere.
settings = Settings()
