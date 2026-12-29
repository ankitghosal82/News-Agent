"""Pydantic v2 domain models and API schemas for DispatchOS."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

EditorialFormat = Literal[
    "smart_brevity",
    "executive_brief",
    "investigative",
    "tech_dispatch",
    "social_kit",
]
DepthMode = Literal["quick", "standard", "deep"]
TimeWindow = Literal["24h", "7d", "30d", "all"]
AudienceType = Literal["general", "executive", "developer", "investor"]
ClaimStatus = Literal["verified", "partial", "unverified"]
BeatCadence = Literal["manual", "daily", "weekly"]


def utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


class SourceItem(BaseModel):
    id: int
    title: str
    url: str
    domain: str
    snippet: str = ""
    published_at: str | None = None
    source_type: Literal["news", "web", "rss", "custom_url", "reference"] = "news"
    credibility_tier: Literal["tier_1", "tier_2", "tier_3"] = "tier_2"
    relevance_score: float = 0.8


class ClaimCheck(BaseModel):
    id: int
    claim: str
    status: ClaimStatus = "verified"
    confidence: int = Field(ge=0, le=100, default=85)
    source_ids: list[int] = Field(default_factory=list)
    note: str = ""


class MetricCallout(BaseModel):
    label: str
    value: str
    context: str = ""


class SentimentBreakdown(BaseModel):
    label: Literal["Positive", "Neutral", "Cautious", "Mixed"] = "Neutral"
    score: float = Field(ge=-1.0, le=1.0, default=0.0)
    positive_pct: int = 33
    neutral_pct: int = 44
    negative_pct: int = 23


class MarketSnapshot(BaseModel):
    symbol: str
    name: str
    price: float | None = None
    change_pct: float | None = None
    currency: str = "USD"
    sparkline: list[float] = Field(default_factory=list)


class PerspectiveSummary(BaseModel):
    bull_case: list[str] = Field(default_factory=list)
    bear_case: list[str] = Field(default_factory=list)
    synthesis: str = ""


class PodcastLine(BaseModel):
    speaker: Literal["Anchor", "Analyst"]
    text: str


class SocialKit(BaseModel):
    x_thread: list[str] = Field(default_factory=list)
    linkedin_post: str = ""
    slack_digest: str = ""
    tldr: str = ""


class NodeTrace(BaseModel):
    node: str
    label: str
    status: Literal["pending", "running", "completed", "error"] = "completed"
    duration_ms: int = 0
    summary: str = ""
    output_preview: str = ""


class EditionMetrics(BaseModel):
    trust_score: int = Field(ge=0, le=100, default=84)
    neutrality_score: int = Field(ge=0, le=100, default=88)
    source_diversity_score: int = Field(ge=0, le=100, default=80)
    readability_grade: float = 10.2
    reading_time_minutes: int = 3
    word_count: int = 420
    verified_claims: int = 0
    partial_claims: int = 0
    unverified_claims: int = 0
    total_latency_ms: int = 0
    estimated_tokens: int = 0


class GenerateEditionRequest(BaseModel):
    topic: str = Field(..., min_length=2, max_length=240)
    editorial_format: EditorialFormat = "smart_brevity"
    depth: DepthMode = "standard"
    time_window: TimeWindow = "7d"
    audience: AudienceType = "executive"
    angle: str = Field(default="", max_length=300)
    custom_urls: list[str] = Field(default_factory=list, max_length=5)
    compare_perspectives: bool = True
    include_markets: bool = True
    include_audio: bool = True
    beat_id: str | None = None
    provider_override: Literal["auto", "groq", "openai", "gemini", "fallback"] | None = None


class EditionRewriteRequest(BaseModel):
    editorial_format: EditorialFormat
    audience: AudienceType = "executive"
    angle: str = ""


class EditionUpdateRequest(BaseModel):
    is_bookmarked: bool | None = None
    tags: list[str] | None = None
    title: str | None = None


class EditionSummary(BaseModel):
    id: str
    topic: str
    title: str
    subtitle: str
    category: str = "General"
    editorial_format: EditorialFormat
    audience: AudienceType
    depth: DepthMode
    time_window: TimeWindow
    provider: str
    model: str
    is_demo: bool = False
    is_bookmarked: bool = False
    tags: list[str] = Field(default_factory=list)
    trust_score: int = 84
    reading_time_minutes: int = 3
    word_count: int = 400
    source_count: int = 0
    created_at: str


class EditionDetail(EditionSummary):
    draft_markdown: str = ""
    final_markdown: str = ""
    key_takeaways: list[str] = Field(default_factory=list)
    key_metrics: list[MetricCallout] = Field(default_factory=list)
    sources: list[SourceItem] = Field(default_factory=list)
    claims: list[ClaimCheck] = Field(default_factory=list)
    sentiment: SentimentBreakdown = Field(default_factory=SentimentBreakdown)
    perspectives: PerspectiveSummary | None = None
    markets: list[MarketSnapshot] = Field(default_factory=list)
    entities: list[str] = Field(default_factory=list)
    podcast_script: list[PodcastLine] = Field(default_factory=list)
    social_kit: SocialKit = Field(default_factory=SocialKit)
    search_queries: list[str] = Field(default_factory=list)
    pipeline_trace: list[NodeTrace] = Field(default_factory=list)
    metrics: EditionMetrics = Field(default_factory=EditionMetrics)
    beat_id: str | None = None
    audio_available: bool = False
    updated_at: str = Field(default_factory=utc_now_iso)


class ChatMessage(BaseModel):
    id: str
    edition_id: str
    role: Literal["user", "assistant"]
    content: str
    cited_source_ids: list[int] = Field(default_factory=list)
    created_at: str


class ChatAskRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=600)


class BeatItem(BaseModel):
    id: str
    name: str
    topic_query: str
    category: str = "Technology"
    editorial_format: EditorialFormat = "smart_brevity"
    audience: AudienceType = "executive"
    cadence: BeatCadence = "daily"
    is_active: bool = True
    run_count: int = 0
    last_run_at: str | None = None
    last_edition_id: str | None = None
    created_at: str


class BeatCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=80)
    topic_query: str = Field(..., min_length=2, max_length=240)
    category: str = "Technology"
    editorial_format: EditorialFormat = "smart_brevity"
    audience: AudienceType = "executive"
    cadence: BeatCadence = "daily"


class TrendItem(BaseModel):
    id: str
    title: str
    category: str
    source: str
    url: str
    snippet: str = ""
    published_at: str = ""
    suggested_prompt: str = ""


class DiffSegment(BaseModel):
    kind: Literal["equal", "added", "removed"]
    text: str


class DiffResponse(BaseModel):
    left_label: str
    right_label: str
    added_words: int
    removed_words: int
    change_ratio: float
    segments: list[DiffSegment]


class ProviderSettingsUpdate(BaseModel):
    llm_provider: Literal["auto", "groq", "openai", "gemini", "fallback"] | None = None
    default_format: EditorialFormat | None = None
    default_depth: DepthMode | None = None
    default_audience: AudienceType | None = None
    max_search_results: int | None = Field(default=None, ge=3, le=12)
    enable_market_data: bool | None = None


class AnalyticsOverview(BaseModel):
    total_editions: int
    bookmarked_editions: int
    total_sources_verified: int
    total_claims_audited: int
    average_trust_score: float
    total_beats: int
    formats_breakdown: dict[str, int]
    categories_breakdown: dict[str, int]
    recent_runs: list[dict[str, Any]]


class CopilotAction(BaseModel):
    label: str
    kind: Literal["dispatch", "create_beat", "open_edition", "open_page"]
    payload: dict[str, Any] = Field(default_factory=dict)


class CopilotRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=1200)
    active_edition_id: str | None = None
    page_context: str = "studio"
    history: list[dict[str, str]] = Field(default_factory=list, max_length=10)


class CopilotResponse(BaseModel):
    reply: str
    provider: str
    suggested_prompts: list[str] = Field(default_factory=list)
    actions: list[CopilotAction] = Field(default_factory=list)

