"""Live Breaking News & Topic Radar service with TTL cache."""

from __future__ import annotations

import hashlib
import time
import xml.etree.ElementTree as ET
from urllib.parse import quote_plus

import httpx
from bs4 import BeautifulSoup

from app.core.config import get_settings
from app.core.logging import logger
from app.models.schemas import TrendItem

CATEGORY_RSS: dict[str, str] = {
    "Top Stories": "https://news.google.com/rss?hl=en-US&gl=US&ceid=US:en",
    "AI & Tech": "https://news.google.com/rss/headlines/section/topic/TECHNOLOGY?hl=en-US&gl=US&ceid=US:en",
    "Markets": "https://news.google.com/rss/headlines/section/topic/BUSINESS?hl=en-US&gl=US&ceid=US:en",
    "Science": "https://news.google.com/rss/headlines/section/topic/SCIENCE?hl=en-US&gl=US&ceid=US:en",
    "India": "https://news.google.com/rss?hl=en-IN&gl=IN&ceid=IN:en",
    "World": "https://news.google.com/rss/headlines/section/topic/WORLD?hl=en-US&gl=US&ceid=US:en",
}

FALLBACK_TRENDS: list[TrendItem] = [
    TrendItem(
        id="tr_solid_state",
        title="Solid-state EV batteries cross major commercial manufacturing milestone",
        category="Science",
        source="DispatchOS Radar",
        url="https://news.google.com/search?q=solid-state+batteries",
        snippet="Automakers and cell suppliers accelerate pilot production lines targeting higher energy density and faster charging.",
        published_at="Today",
        suggested_prompt="Latest commercial breakthroughs in solid-state EV batteries",
    ),
    TrendItem(
        id="tr_ai_agents",
        title="Enterprise AI shifts from chat copilots to verifiable multi-agent workflows",
        category="AI & Tech",
        source="DispatchOS Radar",
        url="https://news.google.com/search?q=enterprise+AI+agents",
        snippet="Engineering leaders prioritize deterministic orchestration, audit trails, and citation grounding over raw autonomy.",
        published_at="Today",
        suggested_prompt="Enterprise adoption of multi-agent AI workflows and governance",
    ),
    TrendItem(
        id="tr_india_dpi",
        title="India's digital payments and fintech rails expand cross-border settlement",
        category="India",
        source="DispatchOS Radar",
        url="https://news.google.com/search?q=India+UPI+fintech+global",
        snippet="Real-time retail payment corridors deepen across Southeast Asia, the Middle East, and Europe.",
        published_at="Today",
        suggested_prompt="India UPI global expansion and fintech market outlook",
    ),
    TrendItem(
        id="tr_semiconductors",
        title="Custom AI inference silicon challenges legacy GPU data-center margins",
        category="Markets",
        source="DispatchOS Radar",
        url="https://news.google.com/search?q=custom+AI+chips+inference",
        snippet="Hyperscalers balance capital expenditures between training clusters and energy-efficient inference accelerators.",
        published_at="Today",
        suggested_prompt="AI inference chip competition and hyperscaler capex trends",
    ),
    TrendItem(
        id="tr_grid_energy",
        title="Data centers sign record nuclear and grid-scale storage power agreements",
        category="World",
        source="DispatchOS Radar",
        url="https://news.google.com/search?q=data+center+nuclear+energy",
        snippet="Rising compute demand pushes utilities and cloud giants toward firm, low-carbon baseload capacity.",
        published_at="Today",
        suggested_prompt="Nuclear and clean energy deals powering global AI data centers",
    ),
    TrendItem(
        id="tr_biotech_ai",
        title="Generative protein design enters broader clinical trial pipelines",
        category="Science",
        source="DispatchOS Radar",
        url="https://news.google.com/search?q=AI+protein+design+clinical+trials",
        snippet="AI-assisted drug discovery firms report faster preclinical cycles while navigating regulatory validation.",
        published_at="Today",
        suggested_prompt="AI drug discovery and protein design clinical trial milestones",
    ),
]

_cache: dict[str, tuple[float, list[TrendItem]]] = {}


def _make_id(title: str) -> str:
    return "tr_" + hashlib.sha1(title.encode("utf-8")).hexdigest()[:10]


async def fetch_trends(category: str = "Top Stories", limit: int = 12) -> tuple[list[TrendItem], bool]:
    """Fetch live trends for a category with TTL caching. Returns (items, is_live)."""
    ttl = get_settings().trends_cache_ttl_seconds
    norm_cat = category if category in CATEGORY_RSS else "Top Stories"
    cached = _cache.get(norm_cat)
    if cached and (time.monotonic() - cached[0]) < ttl:
        return cached[1][:limit], True

    rss_url = CATEGORY_RSS[norm_cat]
    items: list[TrendItem] = []
    try:
        async with httpx.AsyncClient(timeout=8.0, follow_redirects=True) as client:
            resp = await client.get(rss_url, headers={"User-Agent": "DispatchOS/2.0 Radar"})
            if resp.status_code == 200:
                root = ET.fromstring(resp.text)
                for node in root.findall("./channel/item")[:limit]:
                    raw_title = (node.findtext("title") or "").strip()
                    link = (node.findtext("link") or "").strip()
                    pub = (node.findtext("pubDate") or "").strip()
                    desc = node.findtext("description") or ""
                    source_el = node.find("source")
                    source_name = source_el.text.strip() if source_el is not None and source_el.text else "News Wire"
                    title = raw_title.rsplit(" - ", 1)[0].strip() if " - " in raw_title else raw_title
                    snippet = BeautifulSoup(desc, "html.parser").get_text(" ").strip()
                    snippet = " ".join(snippet.split())[:220]
                    if (
                        not snippet
                        or snippet.lower().startswith(title.lower()[:22])
                        or len(snippet) < len(title) + 18
                    ):
                        snippet = f"Live coverage reported by {source_name}."
                    if title and link:
                        items.append(
                            TrendItem(
                                id=_make_id(title),
                                title=title,
                                category=norm_cat,
                                source=source_name,
                                url=link,
                                snippet=snippet,
                                published_at=pub[:22] if pub else "Recent",
                                suggested_prompt=title,
                            )
                        )
    except Exception as exc:
        logger.debug(f"Live trends RSS unavailable for '{norm_cat}': {exc}")

    if items:
        _cache[norm_cat] = (time.monotonic(), items)
        return items[:limit], True

    # Filtered fallback if live network unavailable
    if norm_cat == "Top Stories":
        return FALLBACK_TRENDS[:limit], False
    filtered = [t for t in FALLBACK_TRENDS if t.category.lower() == norm_cat.lower()]
    return (filtered or FALLBACK_TRENDS)[:limit], False


def list_trend_categories() -> list[str]:
    return list(CATEGORY_RSS.keys())


def build_search_url(query: str) -> str:
    return f"https://news.google.com/search?q={quote_plus(query)}"
