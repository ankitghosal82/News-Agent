"""Application configuration via pydantic-settings."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

ProviderOption = Literal["auto", "groq", "openai", "gemini", "fallback"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "DispatchOS Newsroom API"
    app_version: str = "2.0.0"
    app_env: str = "development"
    app_host: str = "0.0.0.0"
    app_port: int = 8000

    # LLM Providers
    llm_provider: ProviderOption = "auto"
    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"

    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"

    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.0-flash"

    # Storage
    storage_backend: Literal["auto", "sqlite", "firebase"] = "auto"
    database_path: str = "backend/data/newsroom.db"
    audio_cache_dir: str = "backend/data/audio"
    firebase_credentials_json: str = ""
    firebase_project_id: str = ""

    # CORS
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:8000"

    # Operational defaults
    max_search_results: int = 8
    request_rate_limit_per_min: int = 60
    enable_market_data: bool = True
    enable_edge_tts: bool = True
    trends_cache_ttl_seconds: int = 300
    max_custom_urls: int = 5
    max_scrape_bytes: int = 1_500_000

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def db_file(self) -> Path:
        p = Path(self.database_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def audio_dir(self) -> Path:
        p = Path(self.audio_cache_dir)
        p.mkdir(parents=True, exist_ok=True)
        return p

    def active_provider(self) -> str:
        if self.llm_provider == "fallback":
            return "live-web-editorial"
        if self.llm_provider == "groq" and self.groq_api_key.strip():
            return "groq"
        if self.llm_provider == "openai" and self.openai_api_key.strip():
            return "openai"
        if self.llm_provider == "gemini" and self.gemini_api_key.strip():
            return "gemini"
        if self.llm_provider == "auto":
            if self.groq_api_key.strip():
                return "groq"
            if self.openai_api_key.strip():
                return "openai"
            if self.gemini_api_key.strip():
                return "gemini"
        return "live-web-editorial"

    def active_model(self) -> str:
        provider = self.active_provider()
        if provider == "groq":
            return self.groq_model
        if provider == "openai":
            return self.openai_model
        if provider == "gemini":
            return self.gemini_model
        return "dispatchos-extractive-synthesizer-v2"

    def provider_status(self) -> dict[str, object]:
        return {
            "requested_provider": self.llm_provider,
            "active_provider": self.active_provider(),
            "active_model": self.active_model(),
            "configured": {
                "groq": bool(self.groq_api_key.strip()),
                "openai": bool(self.openai_api_key.strip()),
                "gemini": bool(self.gemini_api_key.strip()),
            },
            "models": {
                "groq": self.groq_model,
                "openai": self.openai_model,
                "gemini": self.gemini_model,
            },
            "features": {
                "market_data": self.enable_market_data,
                "edge_tts": self.enable_edge_tts,
                "max_search_results": self.max_search_results,
            },
        }


@lru_cache
def get_settings() -> Settings:
    return Settings()
