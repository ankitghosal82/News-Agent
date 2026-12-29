"""Desk Copilot — context-aware global AI newsroom assistant."""

from __future__ import annotations

import re

from app.agents.llm import build_chat_model
from app.core.logging import logger
from app.models.schemas import (
    BeatItem,
    CopilotAction,
    CopilotRequest,
    CopilotResponse,
    EditionDetail,
    EditionSummary,
)


def _suggest_prompts(active_edition: EditionDetail | None) -> list[str]:
    if active_edition:
        return [
            "Summarize this edition in 3 sharp bullets",
            "Draft a LinkedIn post from this brief",
            "What risks or blind spots should I check?",
            "Turn this topic into a daily Beat",
        ]
    return [
        "Plan a 3-part briefing series on AI agents",
        "Suggest high-signal story angles for India fintech",
        "How do I enable Groq Llama 3.3 locally?",
        "Create a recurring beat idea for semiconductors",
    ]


def _extract_topic_hint(msg: str) -> str:
    cleaned = re.sub(
        r"^(dispatch|write|research|brief me on|create a beat for|track|plan a .*? on|cover|analyze|explain)\s+",
        "",
        msg.strip(),
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"[?.!]+$", "", cleaned).strip()
    if len(cleaned) >= 4 and len(cleaned) <= 90:
        return cleaned
    return ""


async def run_desk_copilot(
    req: CopilotRequest,
    *,
    active_edition: EditionDetail | None,
    editions: list[EditionSummary],
    beats: list[BeatItem],
) -> CopilotResponse:
    """Answer user questions with full awareness of their newsroom workspace and offer 1-click actions."""
    msg = req.message.strip()
    lower = msg.lower()
    llm, provider, _ = build_chat_model(temperature=0.35)

    actions: list[CopilotAction] = []
    suggested = _suggest_prompts(active_edition)

    # Smart context summary for LLM or deterministic assistant
    edition_context = "No edition is currently open."
    if active_edition:
        top_claims = "\n".join(
            f"- [{c.status.upper()} {c.confidence}%] {c.claim}"
            for c in active_edition.claims[:5]
        )
        top_sources = "\n".join(
            f"- [{s.id}] {s.title} ({s.domain}, {s.credibility_tier})"
            for s in active_edition.sources[:5]
        )
        edition_context = (
            f"Active Edition: {active_edition.title}\n"
            f"Topic: {active_edition.topic} | Category: {active_edition.category} | Format: {active_edition.editorial_format}\n"
            f"Trust Score: {active_edition.metrics.trust_score}/100 | Sentiment: {active_edition.sentiment.label} ({active_edition.sentiment.score:+.2f})\n"
            f"Key Takeaways:\n" + "\n".join(f"- {t}" for t in active_edition.key_takeaways[:4]) + "\n"
            f"Top Claims:\n{top_claims}\n"
            f"Top Sources:\n{top_sources}"
        )

    archive_summary = (
        f"Saved Editions ({len(editions)}): "
        + ", ".join(f'"{e.title}" ({e.trust_score}/100)' for e in editions[:6])
    )
    beats_summary = (
        f"Active Beats ({len(beats)}): " + ", ".join(b.name for b in beats[:6])
    )

    # Build helpful deterministic actions based on intent
    if active_edition and any(w in lower for w in ("beat", "track", "daily", "monitor", "watch")):
        actions.append(
            CopilotAction(
                label=f"Track \"{active_edition.category}\" Beat",
                kind="create_beat",
                payload={
                    "name": active_edition.topic[:48],
                    "topic_query": active_edition.topic,
                    "category": active_edition.category,
                    "editorial_format": active_edition.editorial_format,
                    "audience": active_edition.audience,
                    "cadence": "daily",
                },
            )
        )
    elif any(w in lower for w in ("beat", "track", "watch", "monitor")):
        hint = _extract_topic_hint(msg) or "AI Infrastructure & Chips"
        actions.append(
            CopilotAction(
                label=f"Create Beat: {hint[:28]}",
                kind="create_beat",
                payload={
                    "name": hint[:48].title(),
                    "topic_query": f"{hint} latest news analysis",
                    "category": "AI & Tech",
                    "editorial_format": "smart_brevity",
                    "audience": "executive",
                    "cadence": "daily",
                },
            )
        )

    if any(w in lower for w in ("dispatch", "brief me", "write about", "research", "plan", "story angle")):
        hint = _extract_topic_hint(msg)
        if hint:
            actions.append(
                CopilotAction(
                    label=f"Dispatch: {hint[:32]}",
                    kind="dispatch",
                    payload={"topic": hint},
                )
            )
    if any(w in lower for w in ("radar", "trending", "breaking", "headlines")):
        actions.append(CopilotAction(label="Open Live Radar", kind="open_page", payload={"page": "trends"}))
    if any(w in lower for w in ("archive", "saved", "compare", "past editions")):
        actions.append(CopilotAction(label="Open Archive", kind="open_page", payload={"page": "archive"}))

    # Try live LLM if configured
    if llm is not None:
        try:
            from langchain_core.prompts import ChatPromptTemplate

            prompt = ChatPromptTemplate.from_messages([
                (
                    "system",
                    "You are **Desk Copilot**, the sharp, helpful editorial assistant inside DispatchOS "
                    "(an Autonomous AI Newsroom). Keep answers concise, structured with markdown bullets when helpful, "
                    "and strictly grounded in the workspace context below. Never invent facts or fake URLs. "
                    "When appropriate, suggest sharper follow-up research angles, editorial formats, or ways to verify claims.",
                ),
                (
                    "human",
                    "Workspace Context:\n{edition_context}\n\n{archive_summary}\n{beats_summary}\nCurrent Page: {page}\n\nUser: {message}",
                ),
            ])
            resp = await (prompt | llm).ainvoke({
                "edition_context": edition_context,
                "archive_summary": archive_summary,
                "beats_summary": beats_summary,
                "page": req.page_context,
                "message": msg,
            })
            text = resp.content if hasattr(resp, "content") else str(resp)
            if isinstance(text, str) and text.strip():
                return CopilotResponse(
                    reply=text.strip(),
                    provider=provider,
                    suggested_prompts=suggested,
                    actions=actions[:3],
                )
        except Exception as exc:  # noqa: BLE001
            logger.warning(f"Desk Copilot LLM call fell back to local helper: {exc}")

    # Rich deterministic intelligent Desk Copilot (works out of the box with zero API key!)
    reply = _build_local_copilot_reply(msg, lower, active_edition, editions, beats)
    return CopilotResponse(
        reply=reply,
        provider="desk-copilot-local",
        suggested_prompts=suggested,
        actions=actions[:3],
    )


def _build_local_copilot_reply(
    msg: str,
    lower: str,
    active_edition: EditionDetail | None,
    editions: list[EditionSummary],
    beats: list[BeatItem],
) -> str:
    # 1. Setup / API key / GitHub help
    if any(w in lower for w in ("groq", "api key", "openai", "gemini", "setup", "configure", ".env", "install", "docker")):
        return (
            "### Running DispatchOS at Full Power\n"
            "DispatchOS works right away in **Live Web Mode** (no key required). To unlock **Llama 3.3 70B** via Groq:\n"
            "1. Copy `.env.example` to `.env` in the repo root.\n"
            "2. Set `GROQ_API_KEY=your_key_here` (keep `LLM_PROVIDER=auto`).\n"
            "3. Restart the backend (`./start.sh` or `docker compose up --build`).\n\n"
            "You can also switch between **Groq**, **OpenAI**, and **Gemini** in **Settings** — keys stay server-side and are never returned by `/api/settings`."
        )

    # 2. LinkedIn / X / social post request on active edition
    if active_edition and any(w in lower for w in ("linkedin", "twitter", "x post", "thread", "social", "share")):
        return (
            f"### Ready-to-Post LinkedIn Draft\n"
            f"{active_edition.social_kit.linkedin_post}\n\n"
            f"*Tip: Open the **Social** tab inside the reader to copy the full X thread, Slack digest, or download a **LinkedIn Showcase Card** SVG.*"
        )

    # 3. Summarize active edition
    if active_edition and any(w in lower for w in ("summarize", "summary", "tldr", "tl;dr", "bullet", "key point", "explain")):
        takeaways = active_edition.key_takeaways[:3] or [active_edition.subtitle]
        bullets = "\n".join(f"- {t}" for t in takeaways)
        return (
            f"### 30-Second Brief: {active_edition.title}\n"
            f"{bullets}\n\n"
            f"**Editorial Quality:** Trust **{active_edition.metrics.trust_score}/100** · "
            f"{len(active_edition.sources)} sources · Sentiment **{active_edition.sentiment.label}** (`{active_edition.sentiment.score:+.2f}`)."
        )

    # 4. Risks / blind spots / verification questions
    if active_edition and any(w in lower for w in ("risk", "blind spot", "verify", "critique", "weak", "bias", "check")):
        partial = [c for c in active_edition.claims if c.status != "verified"]
        bear = active_edition.perspectives.bear_case if active_edition.perspectives else []
        lines = [f"### Editorial QA Check — {active_edition.title}"]
        lines.append(
            f"- **Source Diversity:** `{active_edition.metrics.source_diversity_score}%` across "
            f"`{len({s.domain for s in active_edition.sources})}` unique domains "
            f"({sum(1 for s in active_edition.sources if s.credibility_tier == 'tier_1')} Tier-1)."
        )
        if bear:
            lines.append(f"- **Primary Risk Angle:** {bear[0]}")
        if partial:
            lines.append(f"- **Needs Double-Check:** {len(partial)} claim(s) marked partial/unverified — e.g. *{partial[0].claim[:110]}*.")
        else:
            lines.append("- **Claim Ledger:** All audited claims currently carry `verified` status.")
        lines.append("- **Next Step:** Paste a primary report URL (earnings PDF, government press release, or paper) into **Angle & URLs** to deepen verification.")
        return "\n".join(lines)

    # 5. Story angles / series planning
    if any(w in lower for w in ("plan", "series", "angle", "idea", "suggest", "topic")):
        topic = _extract_topic_hint(msg) or (active_edition.topic if active_edition else "AI infrastructure")
        return (
            f"### 3-Part Editorial Series Plan: *{topic}*\n"
            f"1. **Smart Brevity Dispatch** — *What changed this week?* (Window: `24h`, Audience: `executive`).\n"
            f"2. **Investigative Deep Dive** — *Who wins, who loses, and what primary filings show?* (Depth: `deep`, attach 2 primary URLs).\n"
            f"3. **Investor & Builder Takeaway** — *Unit economics, risks, and adoption timeline* (Format: `executive_brief`, enable `Markets` + `Perspectives`).\n\n"
            f"Click **Dispatch** below to launch Part 1 immediately."
        )

    # 6. Archive / library overview
    if any(w in lower for w in ("archive", "how many", "stats", "library", "beat", "overview")):
        avg_trust = round(sum(e.trust_score for e in editions) / len(editions), 1) if editions else 0
        latest = editions[0].title if editions else "None yet"
        return (
            f"### Your Newsroom Snapshot\n"
            f"- **Published Editions:** `{len(editions)}` (Avg Trust Score: **{avg_trust}/100**)\n"
            f"- **Latest Edition:** *{latest}*\n"
            f"- **Configured Beats:** `{len(beats)}` ({', '.join(b.name for b in beats[:3]) or 'none yet'})\n\n"
            f"Want me to suggest a fresh dispatch angle or compare two saved editions?"
        )

    # 7. Default helpful assistant response
    hint = _extract_topic_hint(msg)
    if active_edition:
        return (
            f"I'm monitoring **{active_edition.title}** (Trust `{active_edition.metrics.trust_score}/100`, "
            f"`{len(active_edition.sources)}` sources).\n\n"
            "I can help you:\n"
            "- **Summarize** this edition in 3 bullets\n"
            "- **Audit risks & blind spots** in the claims ledger\n"
            "- **Draft a LinkedIn or X post** ready to publish\n"
            "- **Turn this topic into a daily Beat** or dispatch a follow-up angle"
        )
    extra = f" Ready to research **{hint}** whenever you click Dispatch below." if hint else ""
    return (
        f"I'm **Desk Copilot**, your built-in editorial assistant.{extra}\n\n"
        "Ask me to:\n"
        "- Plan a **3-part briefing series** on any topic\n"
        "- Suggest sharper **angles & primary URLs** to verify\n"
        "- Help configure **Groq / OpenAI / Gemini** keys locally\n"
        "- Review your **Archive & Beats** at a glance"
    )
