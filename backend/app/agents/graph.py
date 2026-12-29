"""6-agent deterministic LangGraph newsroom pipeline with live event streaming."""

from __future__ import annotations

import asyncio
import re
import time
import uuid
from collections.abc import Awaitable, Callable
from typing import Any, TypedDict

from langchain_core.prompts import ChatPromptTemplate
from langgraph.graph import END, START, StateGraph

from app.agents.llm import build_chat_model, extract_json_object
from app.agents.synthesizer import (
    answer_question_fallback,
    build_perspectives_fallback,
    build_podcast_script_fallback,
    build_social_kit_fallback,
    draft_newsletter_fallback,
    ensure_sources,
    fact_check_fallback,
    plan_queries_fallback,
)
from app.core.config import get_settings
from app.core.logging import logger
from app.models.schemas import (
    AudienceType,
    ClaimCheck,
    DepthMode,
    EditionDetail,
    EditionMetrics,
    EditorialFormat,
    GenerateEditionRequest,
    MarketSnapshot,
    MetricCallout,
    NodeTrace,
    PerspectiveSummary,
    PodcastLine,
    SentimentBreakdown,
    SocialKit,
    SourceItem,
    TimeWindow,
    utc_now_iso,
)
from app.services.editorial import (
    analyze_sentiment,
    compute_readability,
    extract_entities,
    extract_numeric_metrics,
    infer_category,
)
from app.services.markets import fetch_market_context
from app.services.search import multi_source_research

EventCallback = Callable[[dict[str, Any]], Awaitable[None]]

FORMAT_INSTRUCTIONS: dict[EditorialFormat, str] = {
    "smart_brevity": (
        "Write in Axios Smart Brevity style with sections: "
        "`## Why it matters`, `## The big picture` (crisp bolded bullets), "
        "`## By the numbers`, and `## What's next`."
    ),
    "executive_brief": (
        "Write an Executive Intelligence Brief for C-suite decision-makers with sections: "
        "`## Executive Summary`, `## Key Intelligence Findings`, "
        "`## Strategic Implications`, and `## Recommended Next Steps`."
    ),
    "investigative": (
        "Write an Investigative Longform dispatch with sections: "
        "`## The Opening Frame`, `## What the Evidence Shows`, "
        "`## Tensions & Open Questions`, and `## Where the Story Goes Next`."
    ),
    "tech_dispatch": (
        "Write a crisp Tech Dispatch for builders and engineers with sections: "
        "`## TL;DR`, `## Signal From the Wire`, and `## Builder Takeaway`."
    ),
    "social_kit": (
        "Write a crisp shareable briefing with sections: "
        "`## Core Hook`, `## Thread-Ready Highlights`, and `## One-Line Takeaway`."
    ),
}

DEPTH_MAX_SOURCES: dict[DepthMode, int] = {
    "quick": 4,
    "standard": 8,
    "deep": 12,
}


class NewsroomState(TypedDict, total=False):
    request: dict[str, Any]
    topic: str
    editorial_format: EditorialFormat
    depth: DepthMode
    time_window: TimeWindow
    audience: AudienceType
    angle: str
    custom_urls: list[str]
    compare_perspectives: bool
    include_markets: bool
    include_audio: bool
    provider_override: str | None
    provider: str
    model: str
    search_queries: list[str]
    sources: list[SourceItem]
    used_offline_fallback: bool
    raw_facts: str
    entities: list[str]
    key_metrics: list[MetricCallout]
    sentiment: SentimentBreakdown
    markets: list[MarketSnapshot]
    title: str
    subtitle: str
    draft_markdown: str
    final_markdown: str
    claims: list[ClaimCheck]
    trust_score: int
    perspectives: PerspectiveSummary | None
    podcast_script: list[PodcastLine]
    social_kit: SocialKit
    key_takeaways: list[str]
    trace: list[NodeTrace]
    estimated_tokens: int


async def _invoke_llm_text(llm: Any, system_prompt: str, human_prompt: str, vars_dict: dict[str, Any]) -> tuple[str | None, int]:
    if llm is None:
        return None, 0
    try:
        prompt = ChatPromptTemplate.from_messages([("system", system_prompt), ("human", human_prompt)])
        chain = prompt | llm
        resp = await asyncio.wait_for(chain.ainvoke(vars_dict), timeout=40.0)
        content = resp.content if hasattr(resp, "content") else str(resp)
        if not isinstance(content, str):
            content = str(content)
        est_tokens = max(1, (len(system_prompt) + len(human_prompt) + len(content)) // 4)
        return content.strip(), est_tokens
    except Exception as exc:
        logger.warning(f"LLM invocation fell back to deterministic engine: {exc}")
        return None, 0


def _parse_headline_and_subtitle(md: str, fallback_title: str, fallback_sub: str) -> tuple[str, str]:
    title = fallback_title
    subtitle = fallback_sub
    for line in md.splitlines():
        s = line.strip()
        if s.startswith("# "):
            title = s[2:].strip().strip("*# ")
            break
    for line in md.splitlines():
        s = line.strip()
        if s.startswith("*") and s.endswith("*") and len(s) > 10 and not s.startswith("**"):
            subtitle = s.strip("* ").strip()
            break
    return title, subtitle


def _extract_takeaways(md: str, sources: list[SourceItem]) -> list[str]:
    takeaways: list[str] = []
    for line in md.splitlines():
        s = line.strip()
        if s.startswith(("- ", "* ")) and "### Sources" not in s:
            cleaned = re.sub(r"\[(\d+)\]", "", s[2:]).strip()
            cleaned = re.sub(r"\*\*", "", cleaned)
            if 24 < len(cleaned) < 220 and not cleaned.startswith("http"):
                takeaways.append(cleaned)
        if len(takeaways) >= 3:
            break
    if not takeaways:
        takeaways = [f"{s.title} ({s.domain})" for s in sources[:3]]
    return takeaways


async def run_newsroom_pipeline(
    req: GenerateEditionRequest,
    *,
    emit: EventCallback | None = None,
) -> EditionDetail:
    """Execute the 6-agent LangGraph pipeline and emit live SSE events."""
    settings = get_settings()
    run_start = time.perf_counter()
    llm, provider, model = build_chat_model(req.provider_override)
    trace_list: list[NodeTrace] = []

    async def notify(payload: dict[str, Any]) -> None:
        if emit is not None:
            await emit(payload)

    def record_trace(node: str, label: str, duration_ms: int, summary: str, preview: str) -> NodeTrace:
        t = NodeTrace(
            node=node,
            label=label,
            status="completed",
            duration_ms=duration_ms,
            summary=summary,
            output_preview=preview[:500],
        )
        trace_list.append(t)
        return t

    # --- Node 1: Desk Planner ---
    async def planner_node(state: NewsroomState) -> dict[str, Any]:
        t0 = time.perf_counter()
        await notify({"type": "node_started", "node": "planner", "label": "Desk Planner", "message": "Decomposing topic into targeted research queries..."})
        topic = state["topic"]
        queries = plan_queries_fallback(topic, state["time_window"], state.get("angle", ""))
        tokens = 0
        if llm is not None:
            raw, tokens = await _invoke_llm_text(
                llm,
                "You are a Senior Assignment Editor. Output ONLY valid JSON: "
                '{"queries": ["q1", "q2", "q3"]}. Create 3 sharp, non-redundant news search queries.',
                "Topic: {topic}\nTime window: {window}\nEditorial angle: {angle}",
                {"topic": topic, "window": state["time_window"], "angle": state.get("angle") or "general"},
            )
            parsed = extract_json_object(raw or "")
            if parsed and isinstance(parsed.get("queries"), list):
                cleaned_q = [str(q).strip() for q in parsed["queries"] if str(q).strip()][:3]
                if cleaned_q:
                    queries = cleaned_q
        ms = int((time.perf_counter() - t0) * 1000)
        summary = f"Planned {len(queries)} targeted search queries"
        tr = record_trace("planner", "Desk Planner", ms, summary, " | ".join(queries))
        await notify({"type": "node_completed", "node": "planner", "trace": tr.model_dump()})
        return {"search_queries": queries, "estimated_tokens": state.get("estimated_tokens", 0) + tokens}

    # --- Node 2: Multi-Source Researcher ---
    async def researcher_node(state: NewsroomState) -> dict[str, Any]:
        t0 = time.perf_counter()
        await notify({"type": "node_started", "node": "researcher", "label": "Multi-Source Researcher", "message": "Querying News, Web, RSS feeds & custom URLs..."})
        max_res = min(12, max(settings.max_search_results, DEPTH_MAX_SOURCES.get(state["depth"], 8)))
        sources, used_live = await multi_source_research(
            state["topic"],
            state.get("search_queries", [state["topic"]]),
            time_window=state["time_window"],
            max_results=max_res,
            custom_urls=state.get("custom_urls", []),
        )
        sources, used_offline = ensure_sources(state["topic"], sources)
        corpus_lines = [
            f"[{s.id}] ({s.domain}, {s.credibility_tier}) {s.title}: {s.snippet}"
            for s in sources
        ]
        raw_facts = "\n".join(corpus_lines)
        tokens = 0
        if llm is not None and not used_offline:
            distilled, tokens = await _invoke_llm_text(
                llm,
                "You are a Senior Investigative Researcher. Extract dense, strictly factual bullet points, "
                "dates, quotes, and statistics from the sources. Preserve inline source citations like [1], [2]. "
                "Do NOT invent facts or add intro/outro prose.",
                "Topic: {topic}\nSources:\n{corpus}",
                {"topic": state["topic"], "corpus": raw_facts[:7000]},
            )
            if distilled:
                raw_facts = distilled
        ms = int((time.perf_counter() - t0) * 1000)
        tier1 = sum(1 for s in sources if s.credibility_tier == "tier_1")
        mode_tag = "offline frame" if used_offline else ("live web" if used_live else "sources")
        summary = f"Collected {len(sources)} sources ({tier1} Tier-1) via {mode_tag}"
        tr = record_trace("researcher", "Source Researcher", ms, summary, "\n".join(f"[{s.id}] {s.title}" for s in sources[:5]))
        await notify({"type": "sources_ready", "sources": [s.model_dump() for s in sources]})
        await notify({"type": "node_completed", "node": "researcher", "trace": tr.model_dump()})
        return {
            "sources": sources,
            "raw_facts": raw_facts,
            "used_offline_fallback": used_offline,
            "estimated_tokens": state.get("estimated_tokens", 0) + tokens,
        }

    # --- Node 3: Market & Context Analyst ---
    async def analyst_node(state: NewsroomState) -> dict[str, Any]:
        t0 = time.perf_counter()
        await notify({"type": "node_started", "node": "analyst", "label": "Market Analyst", "message": "Scoring sentiment, extracting entities & checking markets..."})
        corpus = state.get("raw_facts", "")
        sources = state.get("sources", [])
        sentiment = analyze_sentiment(corpus)
        entities = extract_entities(corpus, state["topic"], limit=10)
        metrics = extract_numeric_metrics(corpus, limit=4)
        if len(metrics) < 2 and sources:
            unique_domains = len({s.domain for s in sources})
            tier1_cnt = sum(1 for s in sources if s.credibility_tier == "tier_1")
            metrics = [
                MetricCallout(label="Sources Checked", value=str(len(sources)), context="Deduplicated news, web, and RSS reports."),
                MetricCallout(label="Unique Outlets", value=str(unique_domains), context="Independent publisher domains cited."),
                MetricCallout(label="Tier-1 Signals", value=str(tier1_cnt), context="Major wire, government, or academic domains."),
                MetricCallout(label="Coverage Tone", value=sentiment.label, context=f"Polarity score {sentiment.score:+.2f} across retrieved reports."),
            ]
        markets: list[MarketSnapshot] = []
        if state.get("include_markets") and settings.enable_market_data and not state.get("used_offline_fallback"):
            markets = await fetch_market_context(state["topic"], corpus[:1200])
        ms = int((time.perf_counter() - t0) * 1000)
        summary = f"Sentiment: {sentiment.label} ({sentiment.score:+.2f}) · {len(entities)} entities · {len(markets)} tickers"
        preview = f"Entities: {', '.join(entities[:6]) or 'None'} | Key stats: {', '.join(m.value for m in metrics[:3]) or 'None'}"
        tr = record_trace("analyst", "Market Analyst", ms, summary, preview)
        await notify({"type": "node_completed", "node": "analyst", "trace": tr.model_dump()})
        return {
            "sentiment": sentiment,
            "entities": entities,
            "key_metrics": metrics,
            "markets": markets,
        }

    # --- Node 4: Lead Writer ---
    async def writer_node(state: NewsroomState) -> dict[str, Any]:
        t0 = time.perf_counter()
        await notify({"type": "node_started", "node": "writer", "label": "Lead Writer", "message": f"Drafting {state['editorial_format'].replace('_', ' ').title()} edition..."})
        sources = state.get("sources", [])
        fmt = state["editorial_format"]
        fb_title, fb_sub, fb_md = draft_newsletter_fallback(
            state["topic"],
            sources,
            editorial_format=fmt,
            audience=state["audience"],
            angle=state.get("angle", ""),
        )
        title, subtitle, draft_md = fb_title, fb_sub, fb_md
        tokens = 0
        if llm is not None and not state.get("used_offline_fallback"):
            style_guide = FORMAT_INSTRUCTIONS.get(fmt, FORMAT_INSTRUCTIONS["smart_brevity"])
            raw_draft, tokens = await _invoke_llm_text(
                llm,
                f"You are a world-class Editor at an acclaimed publication (like The Economist & Axios). "
                f"{style_guide}\n"
                "CRITICAL RULES:\n"
                "1. Start with a compelling `# Title` (no emojis).\n"
                "2. Follow immediately with a single *italicized deck/subtitle*.\n"
                "3. Cite facts inline using bracketed source numbers like [1], [2].\n"
                "4. Use ONLY facts present in the verified research corpus. Never invent numbers.\n"
                "5. Keep tone crisp, neutral, and deeply informative for the target audience.",
                "Topic: {topic}\nAudience: {audience}\nEditorial Angle: {angle}\n\nVerified Research:\n{facts}",
                {
                    "topic": state["topic"],
                    "audience": state["audience"],
                    "angle": state.get("angle") or "Balanced comprehensive overview",
                    "facts": state.get("raw_facts", "")[:7000],
                },
            )
            if raw_draft and len(raw_draft) > 180:
                draft_md = raw_draft
                title, subtitle = _parse_headline_and_subtitle(draft_md, fb_title, fb_sub)
        ms = int((time.perf_counter() - t0) * 1000)
        wc = len(draft_md.split())
        summary = f"Drafted {wc}-word {fmt.replace('_', ' ')} edition"
        tr = record_trace("writer", "Lead Writer", ms, summary, draft_md[:420])
        await notify({"type": "node_completed", "node": "writer", "trace": tr.model_dump()})
        return {
            "title": title,
            "subtitle": subtitle,
            "draft_markdown": draft_md,
            "estimated_tokens": state.get("estimated_tokens", 0) + tokens,
        }

    # --- Node 5: Fact-Checker & Claim Auditor ---
    async def fact_checker_node(state: NewsroomState) -> dict[str, Any]:
        t0 = time.perf_counter()
        await notify({"type": "node_started", "node": "fact_checker", "label": "Fact-Checker & Auditor", "message": "Auditing claims, neutralizing bias & building citations..."})
        sources = state.get("sources", [])
        draft_md = state.get("draft_markdown", "")
        final_md, claims, trust_score = fact_check_fallback(draft_md, sources)
        tokens = 0
        if llm is not None and not state.get("used_offline_fallback"):
            src_digest = "\n".join(f"[{s.id}] {s.title} ({s.domain}): {s.snippet[:260]}" for s in sources[:8])
            raw_audit, tokens = await _invoke_llm_text(
                llm,
                "You are a Chief Fact-Checker & Standards Editor. "
                "Audit the draft against the source list. Return ONLY valid JSON with keys:\n"
                '{"trust_score": 0-100, "polished_markdown": "full cleaned markdown ending with --- and ### Sources Cited list", '
                '"claims": [{"claim": "...", "status": "verified|partial|unverified", "confidence": 0-100, "source_ids": [1], "note": "..."}]}'
                "\nNeutralize sensational adjectives and ensure every claim cites real source IDs.",
                "Draft:\n{draft}\n\nSources:\n{sources}",
                {"draft": draft_md[:5500], "sources": src_digest[:4000]},
            )
            parsed = extract_json_object(raw_audit or "")
            if parsed:
                pm = str(parsed.get("polished_markdown") or "").strip()
                if len(pm) > 150:
                    final_md = pm
                    if "### Sources Cited" not in final_md:
                        src_lines = [f"- [{s.id}] [{s.title}]({s.url}) — *{s.domain}*" for s in sources]
                        final_md = final_md.rstrip() + "\n\n---\n### Sources Cited\n" + "\n".join(src_lines) + "\n"
                raw_claims = parsed.get("claims")
                if isinstance(raw_claims, list) and raw_claims:
                    parsed_claims: list[ClaimCheck] = []
                    for idx, item in enumerate(raw_claims[:8], start=1):
                        if not isinstance(item, dict) or not item.get("claim"):
                            continue
                        status_val = str(item.get("status", "verified")).lower()
                        if status_val not in {"verified", "partial", "unverified"}:
                            status_val = "partial"
                        conf_val = int(max(30, min(99, int(item.get("confidence", 80)))))
                        sids = [int(x) for x in item.get("source_ids", []) if isinstance(x, (int, str)) and str(x).isdigit()]
                        parsed_claims.append(
                            ClaimCheck(
                                id=idx,
                                claim=str(item["claim"])[:260],
                                status=status_val,  # type: ignore[arg-type]
                                confidence=conf_val,
                                source_ids=sids or [1],
                                note=str(item.get("note", ""))[:200],
                            )
                        )
                    if parsed_claims:
                        claims = parsed_claims
                if isinstance(parsed.get("trust_score"), (int, float)):
                    trust_score = int(max(40, min(99, parsed["trust_score"])))

        v_cnt = sum(1 for c in claims if c.status == "verified")
        p_cnt = sum(1 for c in claims if c.status == "partial")
        u_cnt = sum(1 for c in claims if c.status == "unverified")
        ms = int((time.perf_counter() - t0) * 1000)
        summary = f"Trust Score {trust_score}/100 · {v_cnt} verified, {p_cnt} partial, {u_cnt} flagged"
        tr = record_trace("fact_checker", "Fact-Checker", ms, summary, "\n".join(f"[{c.status.upper()}] {c.claim[:90]}" for c in claims[:4]))
        await notify({"type": "claims_ready", "claims": [c.model_dump() for c in claims], "trust_score": trust_score})
        await notify({"type": "node_completed", "node": "fact_checker", "trace": tr.model_dump()})
        return {
            "final_markdown": final_md,
            "claims": claims,
            "trust_score": trust_score,
            "estimated_tokens": state.get("estimated_tokens", 0) + tokens,
        }

    # --- Node 6: Audio & Distribution Producer ---
    async def producer_node(state: NewsroomState) -> dict[str, Any]:
        t0 = time.perf_counter()
        await notify({"type": "node_started", "node": "producer", "label": "Audio & Social", "message": "Scripting dual-host briefing, perspectives & social kit..."})
        sources = state.get("sources", [])
        title = state.get("title", state["topic"])
        subtitle = state.get("subtitle", "")
        perspectives = build_perspectives_fallback(state["topic"], sources) if state.get("compare_perspectives") else None
        podcast = build_podcast_script_fallback(title, sources) if state.get("include_audio") else []
        social = build_social_kit_fallback(title, subtitle, sources)
        tokens = 0

        if llm is not None and not state.get("used_offline_fallback"):
            raw_prod, tokens = await _invoke_llm_text(
                llm,
                "You are an Audio & Distribution Producer. Given a verified newsletter, return ONLY valid JSON:\n"
                '{"tldr": "1 sharp sentence", '
                '"x_thread": ["1/ ...", "2/ ...", "3/ ...", "4/ ..."], '
                '"linkedin_post": "professional post", '
                '"slack_digest": "concise Slack mrkdwn digest", '
                '"bull_case": ["point 1", "point 2"], '
                '"bear_case": ["risk 1", "risk 2"], '
                '"synthesis": "balanced 1-sentence view", '
                '"podcast_script": [{"speaker": "Anchor", "text": "..."}, {"speaker": "Analyst", "text": "..."}]}'
                "\nKeep podcast_script to 6 crisp, natural dialogue lines total.",
                "Title: {title}\nNewsletter:\n{md}",
                {"title": title, "md": state.get("final_markdown", "")[:4200]},
            )
            parsed = extract_json_object(raw_prod or "")
            if parsed:
                if isinstance(parsed.get("x_thread"), list) and parsed["x_thread"]:
                    from app.services.evals import sanitize_x_thread

                    social = SocialKit(
                        tldr=str(parsed.get("tldr") or social.tldr)[:280],
                        x_thread=sanitize_x_thread([str(x) for x in parsed["x_thread"][:6]], limit=280),
                        linkedin_post=str(parsed.get("linkedin_post") or social.linkedin_post)[:2000],
                        slack_digest=str(parsed.get("slack_digest") or social.slack_digest)[:1200],
                    )
                if state.get("compare_perspectives") and isinstance(parsed.get("bull_case"), list):
                    perspectives = PerspectiveSummary(
                        bull_case=[str(x) for x in parsed.get("bull_case", [])[:3]],
                        bear_case=[str(x) for x in parsed.get("bear_case", [])[:3]],
                        synthesis=str(parsed.get("synthesis") or ""),
                    )
                if state.get("include_audio") and isinstance(parsed.get("podcast_script"), list):
                    lines: list[PodcastLine] = []
                    for item in parsed["podcast_script"][:8]:
                        if isinstance(item, dict) and item.get("text"):
                            spk = "Analyst" if "analyst" in str(item.get("speaker", "")).lower() else "Anchor"
                            lines.append(PodcastLine(speaker=spk, text=str(item["text"])[:450]))
                    if len(lines) >= 2:
                        podcast = lines

        takeaways = _extract_takeaways(state.get("final_markdown", ""), sources)
        ms = int((time.perf_counter() - t0) * 1000)
        summary = f"Built {len(podcast)}-line podcast script & {len(social.x_thread)}-post thread kit"
        tr = record_trace("producer", "Audio & Social", ms, summary, social.tldr)
        await notify({"type": "node_completed", "node": "producer", "trace": tr.model_dump()})
        return {
            "perspectives": perspectives,
            "podcast_script": podcast,
            "social_kit": social,
            "key_takeaways": takeaways,
            "estimated_tokens": state.get("estimated_tokens", 0) + tokens,
        }

    # Build deterministic LangGraph StateGraph
    graph = StateGraph(NewsroomState)
    graph.add_node("planner", planner_node)
    graph.add_node("researcher", researcher_node)
    graph.add_node("analyst", analyst_node)
    graph.add_node("writer", writer_node)
    graph.add_node("fact_checker", fact_checker_node)
    graph.add_node("producer", producer_node)

    graph.add_edge(START, "planner")
    graph.add_edge("planner", "researcher")
    graph.add_edge("researcher", "analyst")
    graph.add_edge("analyst", "writer")
    graph.add_edge("writer", "fact_checker")
    graph.add_edge("fact_checker", "producer")
    graph.add_edge("producer", END)

    newsroom = graph.compile()

    initial_state: NewsroomState = {
        "topic": req.topic.strip(),
        "editorial_format": req.editorial_format,
        "depth": req.depth,
        "time_window": req.time_window,
        "audience": req.audience,
        "angle": req.angle.strip(),
        "custom_urls": req.custom_urls,
        "compare_perspectives": req.compare_perspectives,
        "include_markets": req.include_markets,
        "include_audio": req.include_audio,
        "provider_override": req.provider_override,
        "provider": provider,
        "model": model,
        "estimated_tokens": 0,
    }

    await notify({
        "type": "run_started",
        "topic": req.topic.strip(),
        "provider": provider,
        "model": model,
        "nodes": [
            {"node": "planner", "label": "Desk Planner"},
            {"node": "researcher", "label": "Source Researcher"},
            {"node": "analyst", "label": "Market Analyst"},
            {"node": "writer", "label": "Lead Writer"},
            {"node": "fact_checker", "label": "Fact-Checker"},
            {"node": "producer", "label": "Audio & Social"},
        ],
    })

    result = await newsroom.ainvoke(initial_state)

    total_ms = int((time.perf_counter() - run_start) * 1000)
    final_md = result.get("final_markdown", "")
    sources = result.get("sources", [])
    claims = result.get("claims", [])
    grade, word_count, reading_time = compute_readability(final_md)
    unique_domains = len({s.domain for s in sources})
    diversity_score = min(99, max(35, unique_domains * 16 + 18))
    v_cnt = sum(1 for c in claims if c.status == "verified")
    p_cnt = sum(1 for c in claims if c.status == "partial")
    u_cnt = sum(1 for c in claims if c.status == "unverified")
    neutrality = max(60, min(96, int(100 - abs(result.get("sentiment", SentimentBreakdown()).score) * 24)))
    category = infer_category(req.topic, final_md[:600])
    now = utc_now_iso()

    edition = EditionDetail(
        id=f"ed_{uuid.uuid4().hex[:10]}",
        topic=req.topic.strip(),
        title=result.get("title", req.topic.strip()),
        subtitle=result.get("subtitle", ""),
        category=category,
        editorial_format=req.editorial_format,
        audience=req.audience,
        depth=req.depth,
        time_window=req.time_window,
        provider=provider,
        model=model,
        is_demo=bool(result.get("used_offline_fallback", False)),
        is_bookmarked=False,
        tags=[category, req.editorial_format.replace("_", " ").title()],
        trust_score=int(result.get("trust_score", 80)),
        reading_time_minutes=reading_time,
        word_count=word_count,
        source_count=len(sources),
        created_at=now,
        updated_at=now,
        draft_markdown=result.get("draft_markdown", ""),
        final_markdown=final_md,
        key_takeaways=result.get("key_takeaways", []),
        key_metrics=result.get("key_metrics", []),
        sources=sources,
        claims=claims,
        sentiment=result.get("sentiment", SentimentBreakdown()),
        perspectives=result.get("perspectives"),
        markets=result.get("markets", []),
        entities=result.get("entities", []),
        podcast_script=result.get("podcast_script", []),
        social_kit=result.get("social_kit", SocialKit()),
        search_queries=result.get("search_queries", []),
        pipeline_trace=trace_list,
        metrics=EditionMetrics(
            trust_score=int(result.get("trust_score", 80)),
            neutrality_score=neutrality,
            source_diversity_score=diversity_score,
            readability_grade=grade,
            reading_time_minutes=reading_time,
            word_count=word_count,
            verified_claims=v_cnt,
            partial_claims=p_cnt,
            unverified_claims=u_cnt,
            total_latency_ms=total_ms,
            estimated_tokens=int(result.get("estimated_tokens", 0)),
        ),
        beat_id=req.beat_id,
    )
    return edition


async def answer_edition_question(edition: EditionDetail, question: str) -> tuple[str, list[int]]:
    """Answer a follow-up question strictly grounded in an edition's verified sources."""
    llm, _, _ = build_chat_model()
    if llm is not None and not edition.is_demo:
        src_text = "\n".join(f"[{s.id}] {s.title} ({s.domain}): {s.snippet}" for s in edition.sources)
        raw, _ = await _invoke_llm_text(
            llm,
            "You are the DispatchOS Research Desk Assistant. Answer the user's question strictly using "
            "the edition's verified sources and newsletter text below. Cite sources inline as [1], [2]. "
            "If the sources don't cover a detail, state that transparently instead of guessing.",
            "Newsletter Title: {title}\n\nVerified Sources:\n{sources}\n\nQuestion: {question}",
            {"title": edition.title, "sources": src_text[:5500], "question": question},
        )
        if raw:
            cited = sorted({int(m) for m in re.findall(r"\[(\d+)\]", raw) if int(m) <= len(edition.sources)})
            return raw, cited
    return answer_question_fallback(question, edition.sources, edition.final_markdown)


async def rewrite_edition_format(
    source_edition: EditionDetail,
    new_format: EditorialFormat,
    audience: AudienceType,
    angle: str = "",
) -> EditionDetail:
    """Create a new edition rewritten in a different format using the original verified sources."""
    t0 = time.perf_counter()
    llm, provider, model = build_chat_model()
    fb_title, fb_sub, fb_md = draft_newsletter_fallback(
        source_edition.topic,
        source_edition.sources,
        editorial_format=new_format,
        audience=audience,
        angle=angle,
    )
    title, subtitle, final_md = fb_title, fb_sub, fb_md
    if llm is not None and not source_edition.is_demo:
        style_guide = FORMAT_INSTRUCTIONS.get(new_format, FORMAT_INSTRUCTIONS["smart_brevity"])
        raw_md, _ = await _invoke_llm_text(
            llm,
            f"Rewrite this verified newsroom brief into a new format. {style_guide} "
            "Preserve inline source citations [1], [2] and do NOT invent facts.",
            "Audience: {audience}\nExtra Angle: {angle}\nOriginal Edition:\n{orig}",
            {"audience": audience, "angle": angle or "Standard", "orig": source_edition.final_markdown[:5500]},
        )
        if raw_md and len(raw_md) > 150:
            final_md = raw_md
            title, subtitle = _parse_headline_and_subtitle(final_md, fb_title, fb_sub)

    if "### Sources Cited" not in final_md:
        src_lines = [f"- [{s.id}] [{s.title}]({s.url}) — *{s.domain}*" for s in source_edition.sources]
        final_md = final_md.rstrip() + "\n\n---\n### Sources Cited\n" + "\n".join(src_lines) + "\n"

    grade, wc, rtime = compute_readability(final_md)
    now = utc_now_iso()
    new_ed = source_edition.model_copy(deep=True)
    new_ed.id = f"ed_{uuid.uuid4().hex[:10]}"
    new_ed.title = title
    new_ed.subtitle = subtitle
    new_ed.editorial_format = new_format
    new_ed.audience = audience
    new_ed.draft_markdown = source_edition.final_markdown
    new_ed.final_markdown = final_md
    new_ed.provider = provider
    new_ed.model = model
    new_ed.is_bookmarked = False
    new_ed.tags = list(dict.fromkeys([source_edition.category, new_format.replace("_", " ").title(), "Rewritten"]))
    new_ed.word_count = wc
    new_ed.reading_time_minutes = rtime
    new_ed.created_at = now
    new_ed.updated_at = now
    new_ed.metrics.word_count = wc
    new_ed.metrics.reading_time_minutes = rtime
    new_ed.metrics.readability_grade = grade
    new_ed.metrics.total_latency_ms = int((time.perf_counter() - t0) * 1000)
    return new_ed
