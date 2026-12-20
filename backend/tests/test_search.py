from backend.app.services import search


def test_search_results_reject_http_and_normalize_https(monkeypatch) -> None:
    class FakeDDGS:
        def __init__(self, timeout):
            assert timeout == 12

        def text(self, query, max_results):
            assert query == "battery"
            assert max_results == 5
            return [
                {
                    "title": "Primary report",
                    "href": "https://example.org/report#tracking",
                    "body": "Evidence excerpt",
                },
                {
                    "title": "Unsafe protocol",
                    "href": "http://example.org/report",
                    "body": "Not accepted",
                },
            ]

    monkeypatch.setattr(search, "DDGS", FakeDDGS)
    results = search.search_query("battery")

    assert len(results) == 1
    assert results[0]["url"] == "https://example.org/report"
    assert results[0]["domain"] == "example.org"


def test_fetch_rejects_non_https_and_private_addresses() -> None:
    assert search.fetch_public_page("http://example.org") is None
    assert search.fetch_public_page("https://127.0.0.1/private") is None
    assert search.fetch_public_page("https://user@example.org/") is None


def test_search_provider_timeout_is_returned_as_an_explicit_failure(monkeypatch) -> None:
    class FakeDDGS:
        def __init__(self, timeout):
            pass

        def text(self, query, max_results):
            raise TimeoutError("provider timeout")

    monkeypatch.setattr(search, "DDGS", FakeDDGS)

    try:
        search.search_query("research topic")
    except RuntimeError as exc:
        assert "Search failed" in str(exc)
    else:
        raise AssertionError("Search timeouts must not produce empty successful results.")


def test_source_evaluation_deduplicates_and_marks_domain_scores_as_heuristics(
    monkeypatch,
) -> None:
    monkeypatch.setattr(search, "fetch_public_page", lambda _: ("", "Fetched primary text"))
    sources = [
        {
            "id": "1",
            "title": "Research findings about climate",
            "url": "https://agency.gov/report",
            "domain": "agency.gov",
            "snippet": "Climate research data",
            "published_at": None,
        },
        {
            "id": "1",
            "title": "Research findings about climate",
            "url": "https://agency.gov/report",
            "domain": "agency.gov",
            "snippet": "Climate research data",
            "published_at": None,
        },
        {
            "id": "2",
            "title": "Research findings about climate",
            "url": "https://another.org/report",
            "domain": "another.org",
            "snippet": "Climate research data",
            "published_at": None,
        },
    ]

    result = search.evaluate_sources(sources, "climate research")

    assert len(result) == 2
    assert result[0]["source_kind"] == "primary"
    assert result[0]["quality_score"] == 0.9
    assert "heuristic" in result[0]["quality_reason"].lower()
    assert result[0]["content"] == "Fetched primary text"
    assert result[1]["possible_duplicate_of"] == result[0]["id"]
