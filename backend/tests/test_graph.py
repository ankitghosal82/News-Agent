from backend.app.agents import graph
from backend.app.services.providers import ProviderNotConfigured


def _source(url: str = "https://example.org/report") -> dict:
    return {
        "id": "source-001",
        "title": "Research findings",
        "url": url,
        "domain": "example.org",
        "snippet": "A source excerpt with a reported finding.",
        "published_at": None,
    }


def test_research_graph_runs_parallel_queries_and_keeps_unverified_claims_honest(
    monkeypatch,
) -> None:
    monkeypatch.setattr(graph, "search_query", lambda query, max_results: [_source()])
    monkeypatch.setattr(
        graph,
        "evaluate_sources",
        lambda sources, topic: [
            {
                **sources[0],
                "content": "",
                "content_status": "snippet only",
                "source_kind": "other",
                "quality_score": 0.58,
                "quality_reason": "Heuristic",
                "relevance_score": 0.5,
            }
        ],
    )

    def no_provider():
        raise ProviderNotConfigured("test provider missing")

    monkeypatch.setattr(graph, "get_chat_model", no_provider)
    result = graph.build_research_graph().invoke(
        {
            "topic": "grid batteries",
            "depth": "deep",
            "newsletter_type": "report",
            "sources": [],
            "errors": [],
        }
    )

    assert len(result["queries"]) == 6
    assert len(result["progress_events"]) == 6
    assert len(result["ranked_sources"]) == 1
    assert result["claims"][0]["status"] == "Insufficient evidence"
    assert "Evidence-only mode" in result["newsletter"]
    assert result["audit"]["approved"] is False
    assert any("LLM not configured" in error for error in result["errors"])


def test_claims_without_valid_source_ids_are_never_marked_supported(monkeypatch) -> None:
    class FakeStructuredModel:
        def invoke(self, _prompt):
            return graph.ClaimReview(
                claims=[
                    graph.ReviewedClaim(
                        text="A factual statement from a report.",
                        status="Supported",
                        evidence_source_ids=["not-a-real-source"],
                        explanation="The model asserted support.",
                    )
                ]
            )

    class FakeModel:
        def with_structured_output(self, _schema):
            return FakeStructuredModel()

    monkeypatch.setattr(graph, "get_chat_model", lambda: FakeModel())
    state = {
        "topic": "grid batteries",
        "ranked_sources": [_source()],
    }

    result = graph.verify_claims(state)

    assert result["claims"][0]["status"] == "Insufficient evidence"
    assert result["claims"][0]["evidence_source_ids"] == []


def test_research_depth_changes_query_count() -> None:
    assert len(graph._research_queries("topic", "quick", "topic")) == 2
    assert len(graph._research_queries("topic", "standard", "topic")) == 4
    assert len(graph._research_queries("topic", "deep", "topic")) == 6


def test_no_search_results_fails_instead_of_returning_a_success_shaped_report(
    monkeypatch,
) -> None:
    monkeypatch.setattr(graph, "search_query", lambda query, max_results: [])

    try:
        graph.build_research_graph().invoke(
            {
                "topic": "unavailable topic",
                "depth": "quick",
                "newsletter_type": "topic",
                "sources": [],
                "errors": [],
            }
        )
    except RuntimeError as exc:
        assert "without source evidence" in str(exc)
    else:
        raise AssertionError("An empty search must fail rather than create a newsletter.")


def test_contradictory_evidence_status_is_preserved(monkeypatch) -> None:
    class FakeStructuredModel:
        def invoke(self, _prompt):
            return graph.ClaimReview(
                claims=[
                    graph.ReviewedClaim(
                        text="A disputed factual claim.",
                        status="Contradicted",
                        evidence_source_ids=["source-001"],
                        explanation="The cited source contradicts the claim.",
                    )
                ]
            )

    class FakeModel:
        def with_structured_output(self, _schema):
            return FakeStructuredModel()

    monkeypatch.setattr(graph, "get_chat_model", lambda: FakeModel())
    result = graph.verify_claims({"topic": "topic", "ranked_sources": [_source()]})

    assert result["claims"][0]["status"] == "Contradicted"
    assert result["claims"][0]["evidence_source_ids"] == ["source-001"]


def test_invalid_model_output_is_marked_unverified(monkeypatch) -> None:
    class FakeStructuredModel:
        def invoke(self, _prompt):
            raise ValueError("invalid structured model output")

    class FakeModel:
        def with_structured_output(self, _schema):
            return FakeStructuredModel()

    monkeypatch.setattr(graph, "get_chat_model", lambda: FakeModel())
    result = graph.verify_claims({"topic": "topic", "ranked_sources": [_source()]})

    assert result["claims"][0]["status"] == "Insufficient evidence"
    assert any("did not complete" in error for error in result["errors"])


def test_newsletter_is_created_from_verified_claims_and_cited_sources(monkeypatch) -> None:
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
                            explanation="The source directly states this.",
                        )
                    ]
                )
            if self.schema is graph.Publication:
                return graph.Publication(
                    newsletter=(
                        "# Research brief\n\nA supported factual statement [S1].\n\n"
                        "## Sources\n\n[S1] https://example.org/report"
                    ),
                    executive_summary="A concise summary tied to the cited evidence.",
                    key_takeaways=["Check the source details."],
                )
            return graph.EditorialAudit(
                approved=True,
                issues=[],
                notes="The draft uses neutral language and a valid citation.",
            )

    class FakeModel:
        def with_structured_output(self, schema):
            return FakeStructuredModel(schema)

    source = {
        **_source(),
        "content": "The original report supports the stated evidence.",
        "content_status": "page fetched",
        "source_kind": "other",
        "quality_score": 0.58,
        "quality_reason": "Heuristic",
        "relevance_score": 0.9,
    }
    monkeypatch.setattr(graph, "search_query", lambda query, max_results: [_source()])
    monkeypatch.setattr(graph, "evaluate_sources", lambda sources, topic: [source])
    monkeypatch.setattr(graph, "get_chat_model", lambda: FakeModel())

    result = graph.build_research_graph().invoke(
        {
            "topic": "supported research",
            "depth": "quick",
            "newsletter_type": "report",
            "sources": [],
            "errors": [],
        }
    )

    assert result["claims"][0]["status"] == "Supported"
    assert "[S1]" in result["newsletter"]
    assert result["audit"]["approved"] is True
