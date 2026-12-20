from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "Autonomous AI Newsroom"
    environment: str = "development"
    database_url: str = "sqlite:///./data/newsroom.db"
    llm_provider: Literal["groq", "openai-compatible"] = "groq"
    llm_model: str = "llama-3.3-70b-versatile"
    llm_api_key: str | None = Field(default=None, validation_alias="LLM_API_KEY")
    groq_api_key: str | None = Field(default=None, validation_alias="GROQ_API_KEY")
    llm_base_url: str | None = None
    app_password: str | None = None
    session_secret: str | None = None
    cors_origins: str = "http://localhost:5173"
    rate_limit_per_minute: int = Field(default=10, ge=1, le=120)
    max_active_jobs: int = Field(default=2, ge=1, le=8)
    max_sources: int = Field(default=12, ge=1, le=30)
    fetch_source_pages: bool = True

    @field_validator("app_password", mode="before")
    @classmethod
    def empty_password_disables_local_auth(cls, value: str | None) -> str | None:
        return None if value == "" else value

    @model_validator(mode="after")
    def require_production_auth(self) -> "Settings":
        if self.environment.casefold() == "production":
            if not self.app_password or len(self.app_password) < 16:
                raise ValueError("APP_PASSWORD must contain at least 16 characters in production.")
            if not self.session_secret or len(self.session_secret) < 32:
                raise ValueError(
                    "SESSION_SECRET must contain at least 32 characters in production."
                )
        return self

    @property
    def effective_llm_api_key(self) -> str | None:
        if self.llm_provider == "groq":
            return self.groq_api_key or self.llm_api_key
        return self.llm_api_key

    @property
    def allowed_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
