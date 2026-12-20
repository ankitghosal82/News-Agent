from backend.app.agents import graph
from backend.app.models import ResearchSession
from backend.app.services import research


def test_job_runner_persists_report_and_live_search_events(test_database, monkeypatch) -> None:
    source = {
        "id": "source-001",
        "title": "Research findings",
        "url": "https://example.org/report",
        "domain": "example.org",
        "snippet": "A source excerpt with a reported finding.",
        "published_at": None,
        "content": "The original report supports the stated evidence.",
        "content_status": "page fetched",
        "source_kind": "other",
        "quality_score": 0.58,
        "quality_reason": "Heuristic",
        "relevance_score": 0.9,
        "possible_duplicate_of": None,
    }

    class FakeStructuredModel:
        def __init__(self, schema):
            self.schema = schema

        def invoke(self, _prompt):
            if self.schema is graph.ClaimReview:
                return graph.ClaimReview(
                    claims=[
                        graph.ReviewedClaim(
                            text="A supported factual statement.",
                            status="Supported",
                            evidence_source_ids=["source-001"],
                            explanation="The cited source states the claim.",
                        )
                    ]
                )
            if self.schema is graph.Publication:
                return graph.Publication(
                    newsletter="# Research brief\n\nA report [S1].",
                    executive_summary="A summary based on the saved reporting and citations.",
                    key_takeaways=["Check the source details."],
                )
            return graph.EditorialAudit(
                approved=True,
                issues=[],
                notes="The newsletter uses measured language and valid citations.",
            )

    class FakeModel:
        def with_structured_output(self, schema):
            return FakeStructuredModel(schema)

    monkeypatch.setattr(research, "SessionLocal", test_database)
    monkeypatch.setattr(graph, "search_query", lambda query, max_results: [source])
    monkeypatch.setattr(graph, "evaluate_sources", lambda sources, topic: [source])
    monkeypatch.setattr(graph, "get_chat_model", lambda: FakeModel())
    with test_database() as database:
        session = research.new_session("research topic", "quick", "topic")
        database.add(session)
        database.commit()
        session_id = session.id

    research.run_research_session(session_id)

    with test_database() as database:
        saved = database.get(ResearchSession, session_id)
        assert saved is not None
        assert saved.status == "completed"
        assert saved.newsletter.startswith("# Research brief")
        assert saved.claims[0]["status"] == "Supported"
        assert any("Found 1 sources" in event["detail"] for event in saved.events)
        assert saved.events[-1]["stage"] == "Report ready"
