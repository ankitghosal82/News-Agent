"""FastAPI REST & SSE API routes for DispatchOS."""

from __future__ import annotations

import asyncio
import json
import re
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse, StreamingResponse

from app.agents.copilot import run_desk_copilot
from app.agents.graph import (
    answer_edition_question,
    rewrite_edition_format,
    run_newsroom_pipeline,
)
from app.core.config import get_settings
from app.core.logging import logger
from app.core.security import InMemoryRateLimiter, validate_public_url
from app.db.database import get_db
from app.models.schemas import (
    AnalyticsOverview,
    BeatCreateRequest,
    BeatItem,
    ChatAskRequest,
    ChatMessage,
    CopilotRequest,
    CopilotResponse,
    DiffResponse,
    EditionDetail,
    EditionRewriteRequest,
    EditionSummary,
    EditionUpdateRequest,
    GenerateEditionRequest,
    ProviderSettingsUpdate,
)
from app.services.audio import generate_podcast_mp3
from app.services.editorial import compute_word_diff, render_email_html
from app.services.trends import fetch_trends, list_trend_categories

router = APIRouter(prefix="/api")
_limiter = InMemoryRateLimiter(requests_per_minute=get_settings().request_rate_limit_per_min)


def _enforce_rate_limit(request: Request) -> None:
    client_ip = request.client.host if request.client else "unknown"
    allowed, retry = _limiter.allow(client_ip)
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail=f"Rate limit exceeded. Please retry in {retry}s.",
            headers={"Retry-After": str(retry)},
        )


def _safe_filename(name: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9\-_]+", "-", name.strip().lower()).strip("-")
    return slug[:60] or "dispatch-edition"


# --- System & Settings ---


@router.get("/health")
async def health_check() -> dict[str, Any]:
    settings = get_settings()
    db = get_db()
    return {
        "status": "ok",
        "service": settings.app_name,
        "version": settings.app_version,
        "provider": settings.active_provider(),
        "model": settings.active_model(),
        "editions_count": db.count_editions(),
    }


@router.get("/settings")
async def get_app_settings() -> dict[str, Any]:
    settings = get_settings()
    prefs = get_db().get_preferences()
    return {
        "provider_status": settings.provider_status(),
        "preferences": {
            "llm_provider": prefs.get("llm_provider", settings.llm_provider),
            "default_format": prefs.get("default_format", "smart_brevity"),
            "default_depth": prefs.get("default_depth", "standard"),
            "default_audience": prefs.get("default_audience", "executive"),
            "max_search_results": prefs.get("max_search_results", settings.max_search_results),
            "enable_market_data": prefs.get("enable_market_data", settings.enable_market_data),
        },
    }


@router.patch("/settings")
async def update_app_settings(payload: ProviderSettingsUpdate) -> dict[str, Any]:
    db = get_db()
    data = payload.model_dump(exclude_none=True)
    for k, v in data.items():
        db.set_preference(k, v)
    return await get_app_settings()


@router.get("/analytics", response_model=AnalyticsOverview)
async def get_analytics() -> AnalyticsOverview:
    return get_db().get_analytics()


# --- Trends Radar ---


@router.get("/trends")
async def get_trends(
    category: str = Query(default="Top Stories"),
    limit: int = Query(default=12, ge=1, le=24),
) -> dict[str, Any]:
    items, is_live = await fetch_trends(category=category, limit=limit)
    return {
        "category": category,
        "categories": list_trend_categories(),
        "is_live": is_live,
        "items": [t.model_dump() for t in items],
    }


# --- Editions CRUD & Generation ---


@router.get("/editions", response_model=list[EditionSummary])
async def list_editions(
    search: str = Query(default=""),
    bookmarked: bool = Query(default=False),
    editorial_format: str = Query(default=""),
    category: str = Query(default=""),
    limit: int = Query(default=50, ge=1, le=100),
) -> list[EditionSummary]:
    return get_db().list_editions(
        search=search,
        bookmarked_only=bookmarked,
        editorial_format=editorial_format,
        category=category,
        limit=limit,
    )


@router.get("/editions/{edition_id}", response_model=EditionDetail)
async def get_edition(edition_id: str) -> EditionDetail:
    ed = get_db().get_edition(edition_id)
    if not ed:
        raise HTTPException(status_code=404, detail="Edition not found")
    return ed


@router.patch("/editions/{edition_id}", response_model=EditionDetail)
async def patch_edition(edition_id: str, payload: EditionUpdateRequest) -> EditionDetail:
    updated = get_db().update_edition(
        edition_id,
        is_bookmarked=payload.is_bookmarked,
        tags=payload.tags,
        title=payload.title,
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Edition not found")
    return updated


@router.delete("/editions/{edition_id}")
async def delete_edition(edition_id: str) -> dict[str, bool]:
    deleted = get_db().delete_edition(edition_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Edition not found")
    return {"deleted": True}


@router.post("/editions/generate", response_model=EditionDetail)
async def generate_edition_sync(request: Request, payload: GenerateEditionRequest) -> EditionDetail:
    _enforce_rate_limit(request)
    # Validate custom URLs early
    for url in payload.custom_urls:
        try:
            validate_public_url(url)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=f"Invalid custom URL: {exc}") from exc

    db = get_db()
    if not payload.provider_override:
        prefs = db.get_preferences()
        if prefs.get("llm_provider"):
            payload.provider_override = prefs["llm_provider"]

    edition = await run_newsroom_pipeline(payload)
    db.save_edition(edition)
    db.record_pipeline_run(
        edition_id=edition.id,
        topic=edition.topic,
        provider=edition.provider,
        status="completed",
        total_latency_ms=edition.metrics.total_latency_ms,
        source_count=len(edition.sources),
        trust_score=edition.metrics.trust_score,
    )
    return edition


@router.post("/editions/generate/stream")
async def generate_edition_stream(request: Request, payload: GenerateEditionRequest) -> StreamingResponse:
    """Stream real-time Server-Sent Events as each of the 6 LangGraph agents completes."""
    _enforce_rate_limit(request)
    for url in payload.custom_urls:
        try:
            validate_public_url(url)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=f"Invalid custom URL: {exc}") from exc

    db = get_db()
    if not payload.provider_override:
        prefs = db.get_preferences()
        if prefs.get("llm_provider"):
            payload.provider_override = prefs["llm_provider"]

    queue: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()

    async def emit(event: dict[str, Any]) -> None:
        await queue.put(event)

    async def runner() -> None:
        try:
            edition = await run_newsroom_pipeline(payload, emit=emit)
            db.save_edition(edition)
            db.record_pipeline_run(
                edition_id=edition.id,
                topic=edition.topic,
                provider=edition.provider,
                status="completed",
                total_latency_ms=edition.metrics.total_latency_ms,
                source_count=len(edition.sources),
                trust_score=edition.metrics.trust_score,
            )
            await queue.put({"type": "edition_completed", "edition": edition.model_dump()})
        except Exception as exc:
            logger.exception("Pipeline stream failed")
            db.record_pipeline_run(
                edition_id=None,
                topic=payload.topic,
                provider=payload.provider_override or "auto",
                status="error",
                total_latency_ms=0,
                source_count=0,
                trust_score=0,
                error_message=str(exc)[:300],
            )
            await queue.put({"type": "error", "message": f"Newsroom pipeline error: {exc}"})
        finally:
            await queue.put(None)

    asyncio.create_task(runner())

    async def event_generator():
        while True:
            item = await queue.get()
            if item is None:
                break
            yield f"data: {json.dumps(item)}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


# --- Rewrite, Diff, Export & Audio ---


@router.post("/editions/{edition_id}/rewrite", response_model=EditionDetail)
async def rewrite_edition(request: Request, edition_id: str, payload: EditionRewriteRequest) -> EditionDetail:
    _enforce_rate_limit(request)
    db = get_db()
    orig = db.get_edition(edition_id)
    if not orig:
        raise HTTPException(status_code=404, detail="Edition not found")
    rewritten = await rewrite_edition_format(orig, payload.editorial_format, payload.audience, payload.angle)
    db.save_edition(rewritten)
    return rewritten


@router.get("/editions/{edition_id}/diff", response_model=DiffResponse)
async def get_edition_diff(
    edition_id: str,
    compare_id: str | None = Query(default=None),
) -> DiffResponse:
    db = get_db()
    ed = db.get_edition(edition_id)
    if not ed:
        raise HTTPException(status_code=404, detail="Edition not found")
    if compare_id:
        other = db.get_edition(compare_id)
        if not other:
            raise HTTPException(status_code=404, detail="Comparison edition not found")
        return compute_word_diff(
            ed.final_markdown,
            other.final_markdown,
            left_label=ed.title[:48],
            right_label=other.title[:48],
        )
    return compute_word_diff(
        ed.draft_markdown or ed.final_markdown,
        ed.final_markdown,
        left_label="Writer Draft",
        right_label="Fact-Checked Final",
    )


@router.get("/editions/{edition_id}/export/{fmt}")
async def export_edition(edition_id: str, fmt: str):
    ed = get_db().get_edition(edition_id)
    if not ed:
        raise HTTPException(status_code=404, detail="Edition not found")
    slug = _safe_filename(ed.title)
    if fmt == "md":
        return PlainTextResponse(
            content=ed.final_markdown,
            media_type="text/markdown; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{slug}.md"'},
        )
    if fmt == "html":
        return HTMLResponse(
            content=render_email_html(ed),
            headers={"Content-Disposition": f'attachment; filename="{slug}.html"'},
        )
    if fmt == "json":
        return PlainTextResponse(
            content=ed.model_dump_json(indent=2),
            media_type="application/json; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{slug}.json"'},
        )
    raise HTTPException(status_code=400, detail="Unsupported export format. Use md, html, or json.")


@router.get("/editions/{edition_id}/audio")
async def get_edition_audio(edition_id: str):
    ed = get_db().get_edition(edition_id)
    if not ed:
        raise HTTPException(status_code=404, detail="Edition not found")
    if not ed.podcast_script:
        raise HTTPException(status_code=404, detail="No audio briefing script available for this edition")
    mp3_path = await generate_podcast_mp3(edition_id, ed.podcast_script)
    if not mp3_path or not mp3_path.exists():
        raise HTTPException(
            status_code=503,
            detail="Neural MP3 synthesis is unavailable offline; use the built-in browser voice player.",
        )
    return FileResponse(
        path=str(mp3_path),
        media_type="audio/mpeg",
        filename=f"{_safe_filename(ed.title)}-briefing.mp3",
    )


# --- Grounded Follow-Up Q&A ---


@router.get("/editions/{edition_id}/chat", response_model=list[ChatMessage])
async def list_chat(edition_id: str) -> list[ChatMessage]:
    if not get_db().get_edition(edition_id):
        raise HTTPException(status_code=404, detail="Edition not found")
    return get_db().list_chat_messages(edition_id)


@router.post("/editions/{edition_id}/chat", response_model=list[ChatMessage])
async def ask_edition(request: Request, edition_id: str, payload: ChatAskRequest) -> list[ChatMessage]:
    _enforce_rate_limit(request)
    db = get_db()
    ed = db.get_edition(edition_id)
    if not ed:
        raise HTTPException(status_code=404, detail="Edition not found")
    db.add_chat_message(edition_id, "user", payload.question.strip())
    answer, cited = await answer_edition_question(ed, payload.question.strip())
    db.add_chat_message(edition_id, "assistant", answer, cited)
    return db.list_chat_messages(edition_id)


# --- Topic Beats (Saved Watchlists) ---


@router.get("/beats", response_model=list[BeatItem])
async def list_beats() -> list[BeatItem]:
    return get_db().list_beats()


@router.post("/beats", response_model=BeatItem)
async def create_beat(payload: BeatCreateRequest) -> BeatItem:
    return get_db().create_beat(payload)


@router.delete("/beats/{beat_id}")
async def delete_beat(beat_id: str) -> dict[str, bool]:
    if not get_db().delete_beat(beat_id):
        raise HTTPException(status_code=404, detail="Beat not found")
    return {"deleted": True}


@router.post("/beats/{beat_id}/run", response_model=EditionDetail)
async def run_beat(request: Request, beat_id: str) -> EditionDetail:
    _enforce_rate_limit(request)
    db = get_db()
    beat = db.get_beat(beat_id)
    if not beat:
        raise HTTPException(status_code=404, detail="Beat not found")
    req = GenerateEditionRequest(
        topic=beat.topic_query,
        editorial_format=beat.editorial_format,
        audience=beat.audience,
        depth="standard",
        time_window="7d",
        beat_id=beat.id,
    )
    edition = await run_newsroom_pipeline(req)
    db.save_edition(edition)
    return edition


# --- Global Desk Copilot Assistant ---


@router.post("/copilot", response_model=CopilotResponse)
async def desk_copilot(request: Request, payload: CopilotRequest) -> CopilotResponse:
    _enforce_rate_limit(request)
    db = get_db()
    active_ed = db.get_edition(payload.active_edition_id) if payload.active_edition_id else None
    editions = db.list_editions(limit=12)
    beats = db.list_beats()
    return await run_desk_copilot(
        payload,
        active_edition=active_ed,
        editions=editions,
        beats=beats,
    )


# --- Automated Editorial Evals ---


@router.get("/evals")
async def get_evals_suite() -> dict[str, Any]:
    from app.services.evals import evaluate_all_editions

    db = get_db()
    summaries = db.list_editions(limit=50)
    details = [ed for s in summaries if (ed := db.get_edition(s.id)) is not None]
    return evaluate_all_editions(details)


@router.get("/editions/{edition_id}/eval")
async def get_edition_eval(edition_id: str) -> dict[str, Any]:
    from app.services.evals import evaluate_edition

    ed = get_db().get_edition(edition_id)
    if not ed:
        raise HTTPException(status_code=404, detail="Edition not found")
    return evaluate_edition(ed)


