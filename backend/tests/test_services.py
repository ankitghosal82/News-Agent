"""Unit tests for editorial utilities, SSRF security, and synthesizer fallbacks."""

from __future__ import annotations

import pytest
from app.agents.llm import extract_json_object
from app.agents.synthesizer import (
    draft_newsletter_fallback,
    fact_check_fallback,
    plan_queries_fallback,
)
from app.core.security import InMemoryRateLimiter, validate_public_url
from app.models.schemas import SourceItem
from app.services.editorial import (
    analyze_sentiment,
    compute_readability,
    compute_word_diff,
    extract_entities,
    extract_numeric_metrics,
    infer_category,
)


def test_ssrf_blocks_private_and_internal_urls() -> None:
    for bad in [
        "http://127.0.0.1/admin",
        "http://localhost:8000/api/health",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.5/secret",
        "http://192.168.1.1/",
        "file:///etc/passwd",
        "ftp://example.com/file",
    ]:
        with pytest.raises(ValueError):
            validate_public_url(bad)


def test_ssrf_allows_public_ip_and_https_url() -> None:
    assert validate_public_url("https://example.com/article") == "https://example.com/article"
    assert validate_public_url("https://93.184.216.34/news") == "https://93.184.216.34/news"


def test_rate_limiter_sliding_window() -> None:
    limiter = InMemoryRateLimiter(requests_per_minute=10)
    for _ in range(10):
        allowed, _ = limiter.allow("client-a")
        assert allowed is True
    allowed, retry = limiter.allow("client-a")
    assert allowed is False
    assert retry >= 1


def test_editorial_metrics_and_sentiment() -> None:
    sample = (
        "NVIDIA reported record $35.1 billion quarterly revenue with 94% data-center growth. "
        "Analysts praised the breakthrough demand while warning of tariff risks."
    )
    assert infer_category("NVIDIA AI chips", sample) == "AI & Tech"
    sentiment = analyze_sentiment(sample)
    assert sentiment.positive_pct + sentiment.neutral_pct + sentiment.negative_pct == 100
    assert -1.0 <= sentiment.score <= 1.0

    grade, wc, rtime = compute_readability(sample)
    assert wc > 15
    assert rtime >= 1
    assert 4.0 <= grade <= 18.0

    entities = extract_entities(sample, "NVIDIA")
    assert "NVIDIA" in entities

    metrics = extract_numeric_metrics(sample)
    assert any("35.1" in m.value for m in metrics)


def test_word_diff_detects_edits() -> None:
    diff = compute_word_diff(
        "The model made a shocking leap in speed.",
        "The model made a notable gain in speed and reliability.",
    )
    assert diff.added_words >= 3
    assert diff.removed_words >= 2
    assert any(s.kind == "added" for s in diff.segments)
    assert any(s.kind == "removed" for s in diff.segments)


def test_extract_json_object_handles_fences() -> None:
    raw = 'Here is the result:\n```json\n{"trust_score": 88, "claims": []}\n```\n'
    parsed = extract_json_object(raw)
    assert parsed == {"trust_score": 88, "claims": []}


def test_synthesizer_and_fact_check_pipeline() -> None:
    queries = plan_queries_fallback("solid-state batteries", "7d", "manufacturing scale")
    assert len(queries) == 3

    sources = [
        SourceItem(
            id=1,
            title="Battery pilot line reaches 500 Wh/kg target",
            url="https://reuters.com/battery-news",
            domain="reuters.com",
            snippet="A major automaker pilot line reached 500 Wh/kg energy density in prototype packs.",
            credibility_tier="tier_1",
            source_type="news",
        )
    ]
    title, subtitle, draft = draft_newsletter_fallback(
        "solid-state batteries", sources, editorial_format="smart_brevity", audience="executive"
    )
    assert "solid-state" in title.lower()
    assert subtitle
    assert "## Why it matters" in draft

    final_md, claims, trust = fact_check_fallback(draft, sources)
    assert "### Sources Cited" in final_md
    assert len(claims) == 1
    assert claims[0].status == "verified"
    assert trust >= 70
