import pytest
from pydantic import ValidationError

from backend.app.core.config import Settings


def test_comma_separated_cors_origins_are_accepted(monkeypatch) -> None:
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:5173,https://newsroom.example")

    settings = Settings()

    assert settings.allowed_origins == [
        "http://localhost:5173",
        "https://newsroom.example",
    ]


def test_production_requires_password_and_session_secret() -> None:
    with pytest.raises(ValidationError, match="APP_PASSWORD"):
        Settings(environment="production")

    with pytest.raises(ValidationError, match="SESSION_SECRET"):
        Settings(environment="production", app_password="a-strong-workspace-password")


def test_database_url_uses_psycopg_for_neon_urls() -> None:
    from backend.app.core.database import normalize_database_url

    assert normalize_database_url("postgres://user:pass@host/db") == (
        "postgresql+psycopg://user:pass@host/db"
    )
    assert normalize_database_url("postgresql://user:pass@host/db?sslmode=require") == (
        "postgresql+psycopg://user:pass@host/db?sslmode=require"
    )
    assert normalize_database_url("sqlite:///./data/newsroom.db") == (
        "sqlite:///./data/newsroom.db"
    )
