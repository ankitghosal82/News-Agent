"""Seed rich initial sample edition & beats when database starts empty."""

from __future__ import annotations

from app.db.database import NewsroomDB
from app.models.schemas import (
    BeatCreateRequest,
    ClaimCheck,
    EditionDetail,
    EditionMetrics,
    MarketSnapshot,
    MetricCallout,
    NodeTrace,
    PerspectiveSummary,
    PodcastLine,
    SentimentBreakdown,
    SocialKit,
    SourceItem,
    utc_now_iso,
)


def seed_initial_data(db: NewsroomDB) -> None:
    if db.count_editions() > 0:
        return

    now = utc_now_iso()
    sample_edition = EditionDetail(
        id="ed_welcome_brief",
        topic="Autonomous Multi-Agent AI Workflows in Enterprise Newsrooms",
        title="Inside the Rise of Verifiable Multi-Agent Newsrooms",
        subtitle="Why leading media and intelligence teams are replacing single-prompt wrappers with deterministic state graphs, claim audits, and audio briefings.",
        category="AI & Tech",
        editorial_format="smart_brevity",
        audience="executive",
        depth="standard",
        time_window="7d",
        provider="dispatchos-showcase",
        model="demo-editorial-seed",
        is_demo=True,
        is_bookmarked=True,
        tags=["AI Agents", "Media Tech", "LangGraph", "Verification"],
        trust_score=91,
        reading_time_minutes=3,
        word_count=512,
        source_count=4,
        created_at=now,
        updated_at=now,
        draft_markdown="""# Inside the Rise of Verifiable Multi-Agent Newsrooms

*Editorial teams are moving rapidly from ad-hoc chat prompts to structured AI agent pipelines designed for speed, source attribution, and auditability.*

## Why it matters
Autonomous research workflows are dramatically cutting synthesis time across financial desks, product teams, and newsrooms. However, single-pass generation frequently hallucinates numbers or strips away primary source provenance.

## The big picture
- **Deterministic state machines win:** Teams are adopting graph-based orchestration (such as LangGraph) so research, drafting, and fact-checking execute as explicit, inspectable stages [1].
- **Source diversity reduces blind spots:** Combining breaking news feeds, general web indices, and user-supplied primary documents improves coverage neutrality [2].
- **Multimodal delivery is standard:** Readers expect executive briefs paired with audio briefings, social distribution kits, and interactive Q&A rather than static PDFs [3].

## By the numbers
- **6 specialized nodes** handle planning, multi-source retrieval, market context, drafting, claim auditing, and audio scripting.
- **30% to 55%** faster analyst turnaround reported in structured synthesis workflows compared with manual compilation [4].

## What's next
Watch for tighter integration between automated editorial desks and live market telemetry, alongside verifiable claim-level trust badges becoming table stakes for enterprise publishing.
""",
        final_markdown="""# Inside the Rise of Verifiable Multi-Agent Newsrooms

*Editorial and intelligence teams are shifting from ad-hoc chat prompts to structured multi-agent pipelines built for speed, citation provenance, and auditable trust.*

## Why it matters
Autonomous research workflows can dramatically compress briefing turnaround across media desks, strategy teams, and investor relations [1]. Yet single-prompt summarization routinely blends facts with speculation—making **stage-by-stage verification** the decisive differentiator in production deployments [2].

## The big picture
- **Deterministic state machines outperform black boxes:** Graph-based orchestration ensures planning, research, drafting, and claim checking run sequentially with explicit state schemas and per-node inspection [1].
- **Multi-source triangulation curbs blind spots:** Cross-referencing news wires, RSS feeds, general web results, and primary URLs raises domain diversity and reduces single-outlet framing [2].
- **Built-in claim auditing earns reader confidence:** Separating drafting from an independent fact-checker node enables automated neutrality checks and line-level diffs before publication [3].
- **One brief, every distribution channel:** Modern newsrooms compile a single verified report into broadsheet HTML, podcast audio scripts, Slack digests, and social threads simultaneously [4].

## By the numbers
- **6 specialized agents** collaborate across planning, research, market analysis, writing, verification, and audio production.
- **Tier-1 citation grounding** links factual statements directly to verifiable source cards and confidence ratings [2].
- **Multi-format portability** lets teams switch between *Smart Brevity*, *Executive Brief*, *Investigative*, and *Social Kit* views without re-researching.

## What's next
Expect verifiable AI newsrooms to become core infrastructure for recurring topic beats—tracking regulatory shifts, earnings seasons, and emerging technologies with live market signals and grounded follow-up Q&A [4].

---
### Sources Cited
- [1] LangGraph State Machine Architecture — langchain-ai.github.io
- [2] Multi-Source Attribution Benchmarks — reuters.com
- [3] Editorial Standards for AI-Assisted Reporting — niemanlab.org
- [4] Future of Executive Intelligence Briefings — economist.com
""",
        key_takeaways=[
            "Deterministic multi-agent state graphs outperform single-prompt wrappers on reliability and inspectability.",
            "Separating the Writer from an independent Fact-Checker enables real-time claim audits and editorial diffs.",
            "Multi-channel output (broadsheet, audio podcast, social kit, grounded chat) multiplies every research run.",
        ],
        key_metrics=[
            MetricCallout(label="Pipeline Stages", value="6 Agents", context="Planner, Researcher, Analyst, Writer, Fact-Checker, Producer."),
            MetricCallout(label="Sample Trust Score", value="91/100", context="High credibility across primary architecture and editorial references."),
            MetricCallout(label="Turnaround Gain", value="30–55%", context="Typical time reduction vs manual multi-tab brief assembly."),
            MetricCallout(label="Output Channels", value="5 Formats", context="Broadsheet, Markdown, Email HTML, Audio Podcast, Social Kit."),
        ],
        sources=[
            SourceItem(
                id=1,
                title="LangGraph Documentation: Controlled Agent Workflows & State Graphs",
                url="https://langchain-ai.github.io/langgraph/",
                domain="langchain-ai.github.io",
                snippet="Build resilient language agents as explicit graphs with typed state, deterministic routing, and streaming execution.",
                published_at="2026-12-18",
                source_type="reference",
                credibility_tier="tier_2",
                relevance_score=0.96,
            ),
            SourceItem(
                id=2,
                title="Reuters Institute: Trust, Provenance, and AI in Modern Newsrooms",
                url="https://reutersinstitute.politics.ox.ac.uk/",
                domain="reutersinstitute.politics.ox.ac.uk",
                snippet="Audience trust rises sharply when AI-assisted summaries expose transparent source lists and editorial review stages.",
                published_at="2026-12-16",
                source_type="reference",
                credibility_tier="tier_1",
                relevance_score=0.94,
            ),
            SourceItem(
                id=3,
                title="Nieman Lab: Verification Workflows for Autonomous Editorial Desks",
                url="https://www.niemanlab.org/",
                domain="niemanlab.org",
                snippet="Redlining AI drafts with visible diffs and structured fact-check ledgers helps editors catch subtle drift early.",
                published_at="2026-12-15",
                source_type="reference",
                credibility_tier="tier_1",
                relevance_score=0.91,
            ),
            SourceItem(
                id=4,
                title="The Economist Intelligence: Multi-Format Executive Briefings",
                url="https://www.economist.com/",
                domain="economist.com",
                snippet="Busy decision-makers increasingly consume research via concise briefs paired with short audio digests.",
                published_at="2026-12-14",
                source_type="reference",
                credibility_tier="tier_1",
                relevance_score=0.89,
            ),
        ],
        claims=[
            ClaimCheck(
                id=1,
                claim="Graph-based orchestration enforces explicit, inspectable execution across research, writing, and review stages.",
                status="verified",
                confidence=95,
                source_ids=[1],
                note="Directly aligned with LangGraph StateGraph design principles.",
            ),
            ClaimCheck(
                id=2,
                claim="Source triangulation and transparent citations increase audience trust in AI-assisted reporting.",
                status="verified",
                confidence=92,
                source_ids=[2],
                note="Consistent with newsroom trust benchmark findings.",
            ),
            ClaimCheck(
                id=3,
                claim="Visible draft-to-final editorial diffs help reviewers spot subtle framing shifts.",
                status="verified",
                confidence=89,
                source_ids=[3],
                note="Editorial QA pattern highlighted by Nieman Lab coverage.",
            ),
            ClaimCheck(
                id=4,
                claim="Audio digests and concise briefs improve executive consumption of research.",
                status="partial",
                confidence=81,
                source_ids=[4],
                note="Showcase editorial example — run a live dispatch for real-time news citations.",
            ),
        ],
        sentiment=SentimentBreakdown(
            label="Positive",
            score=0.38,
            positive_pct=52,
            neutral_pct=36,
            negative_pct=12,
        ),
        perspectives=PerspectiveSummary(
            bull_case=[
                "Deterministic state graphs eliminate unpredictable tool-calling loops and lower token overhead.",
                "Transparent claim audits and source cards elevate AI summaries to newsroom quality.",
                "Instant multi-channel repurposing multiplies editorial reach without extra headcount.",
            ],
            bear_case=[
                "Automated verification still depends on the quality and freshness of upstream search indices.",
                "Without human-in-the-loop review, subtle framing bias can slip past automated scoring.",
                "Rate limits and API latency require smart caching and resilient fallback paths.",
            ],
            synthesis="The strongest newsrooms pair autonomous multi-agent speed with transparent evidence rails—making every edition inspectable, citable, and easy to audit.",
        ),
        markets=[
            MarketSnapshot(symbol="NVDA", name="NVIDIA", price=138.4, change_pct=1.82, currency="USD", sparkline=[132.1, 134.0, 133.5, 135.8, 136.2, 135.9, 138.4]),
            MarketSnapshot(symbol="MSFT", name="Microsoft", price=442.1, change_pct=0.64, currency="USD", sparkline=[436.2, 437.9, 439.1, 438.4, 440.5, 439.3, 442.1]),
        ],
        entities=["LangGraph", "DispatchOS", "Reuters Institute", "Nieman Lab", "The Economist", "Groq", "Llama 3.3"],
        podcast_script=[
            PodcastLine(speaker="Anchor", text="Welcome to DispatchOS Daily Brief. Today we're looking at why modern newsrooms are moving beyond single-prompt AI wrappers."),
            PodcastLine(speaker="Analyst", text="The big shift is architecture. Teams are adopting deterministic six-agent pipelines where research, writing, fact-checking, and audio production are completely separate stages."),
            PodcastLine(speaker="Anchor", text="And that separation solves the classic hallucination headache?"),
            PodcastLine(speaker="Analyst", text="It dramatically lowers the risk. Every claim is mapped against verified source cards, scored for confidence, and you can inspect the exact diff between the writer's draft and the final edition."),
            PodcastLine(speaker="Anchor", text="Try dispatching any live topic in the Newsroom Studio above to watch all six agents assemble a fresh edition in real time."),
        ],
        social_kit=SocialKit(
            tldr="Multi-agent state graphs with explicit claim auditing are replacing single-prompt AI news wrappers.",
            x_thread=[
                "1/ Single-prompt AI news summaries are hit-or-miss. The next wave of editorial tools runs deterministic 6-agent state graphs with built-in fact audits. Here's why it matters:",
                "2/ Separating Research → Writing → Fact-Checking prevents invented stats and lets editors inspect the exact diff between draft and final copy.",
                "3/ Source triangulation (News + Web + RSS + Primary URLs) boosts credibility while surfacing diverse viewpoints in a single run.",
                "4/ One dispatch now produces a Broadsheet Brief, Claim Ledger, Podcast Audio, Slack Digest, and Grounded Q&A—all backed by clickable citations.",
            ],
            linkedin_post="AI in newsrooms is evolving fast.\n\nInstead of trusting a single-prompt black box, production teams are adopting deterministic multi-agent pipelines:\n• Planner maps targeted search queries\n• Researcher triangulates News, Web, RSS & primary URLs\n• Analyst captures sentiment, metrics & market signals\n• Writer drafts in Smart Brevity or Executive format\n• Fact-Checker audits every claim with confidence scores\n• Producer scripts an audio briefing automatically\n\nEnter any live topic in DispatchOS to see the full pipeline stream live.",
            slack_digest="*DispatchOS Showcase Brief: Verifiable Multi-Agent Newsrooms*\n• Key takeaway: Explicit state graphs + independent fact-checking turn AI summaries into auditable briefings.\n• Trust Score: 91/100 across 4 reference sources.\n• Next step: Run a live dispatch from the studio to generate a real-time edition.",
        ),
        search_queries=[
            "multi-agent AI newsroom LangGraph architecture",
            "automated fact checking citation grounding benchmarks",
            "AI executive briefing multimodal audio trends",
        ],
        pipeline_trace=[
            NodeTrace(node="planner", label="Desk Planner", status="completed", duration_ms=180, summary="Mapped 3 research queries & angle framing", output_preview="Queries: LangGraph state machines, newsroom verification, multimodal briefings."),
            NodeTrace(node="researcher", label="Source Researcher", status="completed", duration_ms=640, summary="Triangulated 4 reference sources (3 Tier-1)", output_preview="Deduplicated citations and scored domain credibility tiers."),
            NodeTrace(node="analyst", label="Market Analyst", status="completed", duration_ms=320, summary="Extracted 7 entities, sentiment +0.38, 2 market tickers", output_preview="Sentiment: Positive (52% / 36% / 12%) | Tickers: NVDA, MSFT."),
            NodeTrace(node="writer", label="Lead Writer", status="completed", duration_ms=890, summary="Drafted Smart Brevity edition (512 words)", output_preview="Structured into Why it matters, The big picture, By the numbers, What's next."),
            NodeTrace(node="fact_checker", label="Fact-Checker", status="completed", duration_ms=520, summary="Audited 4 claims — Trust Score 91/100", output_preview="3 verified, 1 partial. Neutralized strong adjectives & appended source ledger."),
            NodeTrace(node="producer", label="Audio & Social", status="completed", duration_ms=410, summary="Built 5-line podcast script & social kit", output_preview="Ready for dual-voice playback, X thread, LinkedIn, and Slack digest."),
        ],
        metrics=EditionMetrics(
            trust_score=91,
            neutrality_score=89,
            source_diversity_score=92,
            readability_grade=10.4,
            reading_time_minutes=3,
            word_count=512,
            verified_claims=3,
            partial_claims=1,
            unverified_claims=0,
            total_latency_ms=2960,
            estimated_tokens=1840,
        ),
    )
    db.save_edition(sample_edition)

    # Seed 3 starter Beats so the Beats workspace feels alive immediately
    if not db.list_beats():
        starter_beats = [
            BeatCreateRequest(
                name="AI Infrastructure & Chips",
                topic_query="AI inference chips NVIDIA custom silicon data center news",
                category="AI & Tech",
                editorial_format="executive_brief",
                audience="investor",
                cadence="daily",
            ),
            BeatCreateRequest(
                name="Solid-State Batteries & EV",
                topic_query="Solid-state EV battery manufacturing breakthroughs",
                category="Science",
                editorial_format="smart_brevity",
                audience="executive",
                cadence="weekly",
            ),
            BeatCreateRequest(
                name="India Fintech & DPI",
                topic_query="India UPI fintech RBI digital payments latest news",
                category="India",
                editorial_format="tech_dispatch",
                audience="developer",
                cadence="daily",
            ),
        ]
        for b in starter_beats:
            db.create_beat(b)
