from sqlalchemy.exc import SQLAlchemyError

from backend.app.api import routes
from backend.app.main import _request_times
from backend.app.models import ResearchSession


def test_research_request_validates_topic_and_is_persisted(client) -> None:
    invalid = client.post(
        "/api/v1/research",
        json={"topic": "x", "depth": "quick", "newsletter_type": "topic"},
    )
    assert invalid.status_code == 422

    response = client.post(
        "/api/v1/research",
        json={
            "topic": "Latest battery storage research",
            "depth": "standard",
            "newsletter_type": "report",
        },
    )

    assert response.status_code == 202
    assert response.json()["status"] == "queued"
    assert response.json()["topic"] == "Latest battery storage research"


def test_research_api_is_password_protected_and_logout_clears_session(
    client,
    monkeypatch,
) -> None:
    from backend.app.main import settings

    monkeypatch.setattr(settings, "app_password", "a-strong-workspace-password")
    assert client.get("/api/v1/research").status_code == 401

    invalid_login = client.post("/api/v1/auth/login", json={"password": "incorrect"})
    assert invalid_login.status_code == 401
    assert client.get("/api/v1/research").status_code == 401

    login_response = client.post(
        "/api/v1/auth/login",
        json={"password": "a-strong-workspace-password"},
    )
    assert login_response.status_code == 200
    assert login_response.json() == {"auth_required": True, "authenticated": True}
    assert "httponly" in login_response.headers["set-cookie"].casefold()
    assert client.get("/api/v1/research").status_code == 200

    logout_response = client.post("/api/v1/auth/logout")
    assert logout_response.status_code == 204
    assert client.get("/api/v1/research").status_code == 401


def test_authentication_is_disabled_when_no_password_is_configured(client) -> None:
    from backend.app.main import settings

    settings.app_password = None

    status_response = client.get("/api/v1/auth/me")
    research_response = client.get("/api/v1/research")

    assert status_response.json() == {"auth_required": False, "authenticated": True}
    assert research_response.status_code == 200


def test_login_rate_limit_is_applied(client, monkeypatch) -> None:
    from backend.app.main import _request_times, settings

    monkeypatch.setattr(settings, "app_password", "a-strong-workspace-password")
    _request_times.clear()
    for _ in range(5):
        response = client.post("/api/v1/auth/login", json={"password": "incorrect"})
        assert response.status_code == 401

    limited = client.post("/api/v1/auth/login", json={"password": "incorrect"})

    assert limited.status_code == 429
    assert limited.headers["retry-after"] == "60"


def test_exports_require_a_completed_report(client) -> None:
    created = client.post(
        "/api/v1/research",
        json={"topic": "Research topic", "depth": "quick", "newsletter_type": "topic"},
    )
    session_id = created.json()["id"]

    markdown = client.get(f"/api/v1/research/{session_id}/export.md")
    pdf = client.get(f"/api/v1/research/{session_id}/export.pdf")

    assert markdown.status_code == 409
    assert pdf.status_code == 409


def test_markdown_and_pdf_exports_work_for_completed_reports(
    client,
    test_database,
) -> None:
    with test_database() as database:
        database.add(
            ResearchSession(
                id="report-ready",
                topic="Battery storage",
                depth="standard",
                newsletter_type="report",
                status="completed",
                stage="Report ready",
                newsletter="# Battery storage\n\nA report with cited evidence.",
                executive_summary="A brief evidence-based summary of battery storage.",
                key_takeaways=["Check the source details."],
                sources=[],
                claims=[],
                events=[],
                messages=[],
                errors=[],
                audit={},
            )
        )
        database.commit()

    markdown = client.get("/api/v1/research/report-ready/export.md")
    pdf = client.get("/api/v1/research/report-ready/export.pdf")

    assert markdown.status_code == 200
    assert "text/markdown" in markdown.headers["content-type"]
    assert markdown.text.startswith("# Battery storage")
    assert pdf.status_code == 200
    assert pdf.content.startswith(b"%PDF")


def test_followup_question_requires_finished_research(client) -> None:
    created = client.post(
        "/api/v1/research",
        json={"topic": "Research topic", "depth": "quick", "newsletter_type": "topic"},
    )

    response = client.post(
        f"/api/v1/research/{created.json()['id']}/questions",
        json={"question": "What evidence supports this?"},
    )

    assert response.status_code == 409


def test_readiness_reports_database_failure(client, monkeypatch) -> None:
    class FailedDatabase:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def execute(self, _statement):
            raise SQLAlchemyError("database unavailable")

    monkeypatch.setattr(routes, "SessionLocal", lambda: FailedDatabase())

    response = client.get("/api/v1/readyz")

    assert response.status_code == 503
    assert response.json()["detail"] == "Database is unavailable."


def test_research_rate_limit_returns_retry_after(client, monkeypatch) -> None:
    from backend.app.main import settings

    monkeypatch.setattr(settings, "rate_limit_per_minute", 1)
    _request_times.clear()
    request = {
        "topic": "Rate limit test",
        "depth": "quick",
        "newsletter_type": "topic",
    }
    first = client.post("/api/v1/research", json=request)
    second = client.post("/api/v1/research", json=request)

    assert first.status_code == 202
    assert second.status_code == 429
    assert second.headers["retry-after"] == "60"
