"""Integration tests for DispatchOS FastAPI REST endpoints and SQLite persistence."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from app.db import database as db_module
from app.main import create_app
from app.models.schemas import SourceItem
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    db_file = tmp_path / "test_newsroom.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_file))
    monkeypatch.setenv("LLM_PROVIDER", "fallback")
    monkeypatch.setenv("ENABLE_MARKET_DATA", "false")

    # Reset singleton DB & cached settings for isolated test run
    from app.core.config import get_settings

    get_settings.cache_clear()
    db_module._db_instance = db_module.NewsroomDB(str(db_file))

    app = create_app()
    with TestClient(app) as tc:
        yield tc

    db_module._db_instance = None
    get_settings.cache_clear()


def test_health_and_seeded_edition(client: TestClient) -> None:
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["editions_count"] >= 1

    editions = client.get("/api/editions").json()
    assert len(editions) >= 1
    first_id = editions[0]["id"]

    detail = client.get(f"/api/editions/{first_id}")
    assert detail.status_code == 200
    assert detail.json()["trust_score"] >= 80

    # Root SPA serves built frontend index.html
    root = client.get("/")
    assert root.status_code == 200
    assert "DispatchOS" in root.text


def test_edition_lifecycle_generate_diff_chat_export_delete(client: TestClient) -> None:
    mock_sources = [
        SourceItem(
            id=1,
            title="TestWire: Fusion milestone verified",
            url="https://reuters.com/fusion-test",
            domain="reuters.com",
            snippet="Researchers achieved a sustained 12% net gain milestone during controlled tests.",
            credibility_tier="tier_1",
            source_type="news",
        )
    ]

    with patch("app.agents.graph.multi_source_research", new=AsyncMock(return_value=(mock_sources, True))):
        gen = client.post(
            "/api/editions/generate",
            json={
                "topic": "Commercial nuclear fusion milestones",
                "editorial_format": "executive_brief",
                "audience": "investor",
                "depth": "quick",
                "include_markets": False,
                "provider_override": "fallback",
            },
        )
    assert gen.status_code == 200
    ed = gen.json()
    ed_id = ed["id"]
    assert ed["editorial_format"] == "executive_brief"
    assert len(ed["claims"]) == 1
    assert len(ed["podcast_script"]) >= 2

    # Bookmark toggle
    patched = client.patch(f"/api/editions/{ed_id}", json={"is_bookmarked": True})
    assert patched.status_code == 200
    assert patched.json()["is_bookmarked"] is True

    # Diff
    diff = client.get(f"/api/editions/{ed_id}/diff")
    assert diff.status_code == 200
    assert "segments" in diff.json()

    # Grounded Q&A
    chat = client.post(f"/api/editions/{ed_id}/chat", json={"question": "What milestone was achieved?"})
    assert chat.status_code == 200
    msgs = chat.json()
    assert len(msgs) == 2
    assert msgs[1]["role"] == "assistant"

    # Exports
    assert client.get(f"/api/editions/{ed_id}/export/md").status_code == 200
    assert "<!DOCTYPE html>" in client.get(f"/api/editions/{ed_id}/export/html").text
    assert client.get(f"/api/editions/{ed_id}/export/json").status_code == 200

    # Rewrite
    rw = client.post(
        f"/api/editions/{ed_id}/rewrite",
        json={"editorial_format": "social_kit", "audience": "general"},
    )
    assert rw.status_code == 200
    assert rw.json()["editorial_format"] == "social_kit"

    # Reject SSRF custom URL
    bad_url = client.post(
        "/api/editions/generate",
        json={"topic": "SSRF check", "custom_urls": ["http://127.0.0.1:8000/api/health"]},
    )
    assert bad_url.status_code == 400

    # Delete
    assert client.delete(f"/api/editions/{ed_id}").status_code == 200
    assert client.get(f"/api/editions/{ed_id}").status_code == 404


def test_beats_crud_and_analytics(client: TestClient) -> None:
    created = client.post(
        "/api/beats",
        json={
            "name": "Quantum Computing Desk",
            "topic_query": "quantum error correction milestones",
            "category": "Science",
            "editorial_format": "tech_dispatch",
            "audience": "developer",
            "cadence": "weekly",
        },
    )
    assert created.status_code == 200
    beat_id = created.json()["id"]

    beats = client.get("/api/beats").json()
    assert any(b["id"] == beat_id for b in beats)

    analytics = client.get("/api/analytics")
    assert analytics.status_code == 200
    assert analytics.json()["total_beats"] >= 1

    assert client.delete(f"/api/beats/{beat_id}").status_code == 200


def test_desk_copilot_endpoint(client: TestClient) -> None:
    editions = client.get("/api/editions").json()
    ed_id = editions[0]["id"]

    res = client.post(
        "/api/copilot",
        json={
            "message": "Summarize this edition and turn it into a daily beat",
            "active_edition_id": ed_id,
            "page_context": "studio",
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert len(body["reply"]) > 40
    assert any(a["kind"] == "create_beat" for a in body["actions"])
    assert len(body["suggested_prompts"]) >= 2

