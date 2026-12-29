"""Multi-source research engine: DDGS News + Web, Google News RSS, and SSRF-safe URL scraper."""

from __future__ import annotations

import asyncio
import email.utils
import re
import xml.etree.ElementTree as ET
from urllib.parse import quote_plus, urlparse

import httpx
from bs4 import BeautifulSoup

from app.core.config import get_settings
from app.core.logging import logger
from app.core.security import validate_public_url
from app.models.schemas import SourceItem, TimeWindow

TIER_1_DOMAINS = {
    "reuters.com", "apnews.com", "bloomberg.com", "ft.com", "wsj.com", "nytimes.com",
    "economist.com", "bbc.com", "bbc.co.uk", "theguardian.com", "nature.com",
    "science.org", "cnbc.com", "theverge.com", "arstechnica.com", "wired.com",
    "techcrunch.com", "mit.edu", "harvard.edu", "stanford.edu", "gov",
    "thehindu.com", "indianexpress.com", "livemint.com", "economictimes.indiatimes.com",
    "ieee.org", "technologyreview.com", "financialtimes.com", "axios.com",
}

TIER_2_DOMAINS = {
    "forbes.com", "businessinsider.com", "venturebeat.com", "zdnet.com", "cnet.com",
    "engadget.com", "semafor.com", "politico.com", "axios.com", "moneycontrol.com", "ndtv.com", "hindustantimes.com", "business-standard.com",
    "github.com", "arxiv.org", "openai.com", "deepmind.google", "anthropic.com",
    "microsoft.com", "google.com", "apple.com", "nvidia.com", "meta.com",
}

TIME_WINDOW_TO_DDGS = {
    "24h": "d",
    "7d": "w",
    "30d": "m",
    "all": None,
}


def extract_domain(url: str) -> str:
    try:
        host = urlparse(url).netloc.lower()
        return host.removeprefix("www.")
    except Exception:
        return "web"


def classify_credibility(domain: str) -> str:
    d = domain.lower()
    if any(d == t or d.endswith(f".{t}") for t in TIER_1_DOMAINS):
        return "tier_1"
    if any(d == t or d.endswith(f".{t}") for t in TIER_2_DOMAINS):
        return "tier_2"
    if d.endswith(".gov") or d.endswith(".edu"):
        return "tier_1"
    return "tier_3"


def _clean_text(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip()


def _ddgs_search_sync(query: str, max_results: int, timelimit: str | None, mode: str) -> list[dict]:
    from ddgs import DDGS

    results: list[dict] = []
    with DDGS() as ddgs:
        if mode == "news":
            items = ddgs.news(query, max_results=max_results, timelimit=timelimit)
        else:
            items = ddgs.text(query, max_results=max_results, timelimit=timelimit)
        for item in items or []:
            results.append(item)
    return results


async def _google_news_rss(query: str, max_results: int = 5) -> list[dict]:
    url = f"https://news.google.com/rss/search?q={quote_plus(query)}&hl=en-US&gl=US&ceid=US:en"
    items: list[dict] = []
    try:
        async with httpx.AsyncClient(timeout=8.0, follow_redirects=True) as client:
            resp = await client.get(url, headers={"User-Agent": "DispatchOS/2.0 Newsroom Bot"})
            if resp.status_code != 200:
                return []
        root = ET.fromstring(resp.text)
        for node in root.findall("./channel/item")[:max_results]:
            title = _clean_text(node.findtext("title") or "")
            link = (node.findtext("link") or "").strip()
            pub_raw = (node.findtext("pubDate") or "").strip()
            desc_raw = node.findtext("description") or ""
            soup = BeautifulSoup(desc_raw, "html.parser")
            snippet = _clean_text(soup.get_text(" "))
            source_el = node.find("source")
            source_name = _clean_text(source_el.text) if source_el is not None and source_el.text else ""
            source_url = (source_el.attrib.get("url") or "").strip() if source_el is not None else ""
            publisher_domain = extract_domain(source_url) if source_url else ""
            if " - " in title and source_name:
                title = title.rsplit(" - ", 1)[0].strip()
            # Clean redundant Google News RSS snippets that just repeat the title + outlet name
            norm_title = re.sub(r"[^a-z0-9]+", "", title.lower())
            norm_snip = re.sub(r"[^a-z0-9]+", "", snippet.lower())
            if norm_snip and norm_title and (
                norm_snip.startswith(norm_title[: min(28, len(norm_title))]) or len(snippet) < len(title) + 18
            ):
                if source_name:
                    snippet = f"Latest reporting from {source_name} covering {title}."
                else:
                    snippet = f"Recent wire coverage addressing {title}."
            published_iso = None
            if pub_raw:
                try:
                    dt = email.utils.parsedate_to_datetime(pub_raw)
                    published_iso = dt.isoformat()
                except (TypeError, ValueError):
                    published_iso = pub_raw
            if title and link:
                items.append({
                    "title": title,
                    "url": link,
                    "body": snippet,
                    "date": published_iso,
                    "source": source_name,
                    "publisher_domain": publisher_domain,
                    "source_type": "rss",
                })
    except (httpx.HTTPError, ET.ParseError, OSError) as exc:
        logger.debug(f"RSS search skipped for '{query}': {exc}")
    return items


async def scrape_custom_url(url: str) -> SourceItem | None:
    """Safely fetch and extract article text from a user-supplied URL."""
    settings = get_settings()
    try:
        safe_url = validate_public_url(url)
    except ValueError as exc:
        logger.warning(f"Rejected custom URL '{url}': {exc}")
        return None

    try:
        async with httpx.AsyncClient(timeout=10.0, follow_redirects=False) as client:
            resp = await client.get(
                safe_url,
                headers={"User-Agent": "DispatchOS/2.0 (Editorial Research Bot)"},
            )
            if resp.status_code in {301, 302, 303, 307, 308}:
                loc = resp.headers.get("location")
                if not loc:
                    return None
                safe_url = validate_public_url(loc)
                resp = await client.get(
                    safe_url,
                    headers={"User-Agent": "DispatchOS/2.0 (Editorial Research Bot)"},
                )
            if resp.status_code != 200:
                return None
            ctype = resp.headers.get("content-type", "")
            if "html" not in ctype and "text" not in ctype:
                return None
            raw_bytes = resp.content[: settings.max_scrape_bytes]
        soup = BeautifulSoup(raw_bytes, "html.parser")
        for tag in soup(["script", "style", "nav", "footer", "header", "aside", "noscript"]):
            tag.decompose()
        title = _clean_text(soup.title.string) if soup.title and soup.title.string else extract_domain(safe_url)
        paragraphs = [_clean_text(p.get_text(" ")) for p in soup.find_all("p")]
        body = " ".join(p for p in paragraphs if len(p) > 40)[:1200]
        if not body:
            body = _clean_text(soup.get_text(" "))[:800]
        domain = extract_domain(safe_url)
        return SourceItem(
            id=0,
            title=title[:160],
            url=safe_url,
            domain=domain,
            snippet=body,
            source_type="custom_url",
            credibility_tier=classify_credibility(domain),  # type: ignore[arg-type]
            relevance_score=0.98,
        )
    except Exception as exc:
        logger.warning(f"Failed scraping custom URL '{url}': {exc}")
        return None


async def multi_source_research(
    topic: str,
    queries: list[str],
    *,
    time_window: TimeWindow = "7d",
    max_results: int = 8,
    custom_urls: list[str] | None = None,
) -> tuple[list[SourceItem], bool]:
    """Aggregate news, web, RSS, and custom URL sources. Returns (sources, used_live_network)."""
    timelimit = TIME_WINDOW_TO_DDGS.get(time_window)
    collected: list[SourceItem] = []
    seen_urls: set[str] = set()
    seen_titles: set[str] = set()
    used_live = False

    def add_candidate(raw: dict, source_type: str, base_relevance: float) -> None:
        url = (raw.get("url") or raw.get("href") or "").strip()
        title = _clean_text(raw.get("title") or "")
        snippet = _clean_text(raw.get("body") or raw.get("snippet") or "")
        if not url or not title:
            return
        canon = url.split("#")[0].rstrip("/")
        title_key = re.sub(r"[^a-z0-9]+", "", title.lower())[:52]
        if canon in seen_urls or (title_key and title_key in seen_titles):
            return
        seen_urls.add(canon)
        if title_key:
            seen_titles.add(title_key)
        raw_pub_domain = (raw.get("publisher_domain") or "").strip().lower()
        domain = raw_pub_domain if raw_pub_domain and raw_pub_domain != "news.google.com" else extract_domain(url)
        if domain == "news.google.com" and raw.get("source"):
            domain = re.sub(r"[^a-z0-9.\-]+", "", str(raw["source"]).lower()) or domain
        tier = classify_credibility(domain)
        tier_boost = 0.08 if tier == "tier_1" else (0.03 if tier == "tier_2" else 0.0)
        collected.append(
            SourceItem(
                id=0,
                title=title[:180],
                url=url,
                domain=domain,
                snippet=snippet[:650],
                published_at=raw.get("date") or None,
                source_type=source_type,  # type: ignore[arg-type]
                credibility_tier=tier,  # type: ignore[arg-type]
                relevance_score=round(min(0.99, base_relevance + tier_boost), 2),
            )
        )

    # 1. Custom URLs first (highest priority)
    if custom_urls:
        scrape_tasks = [scrape_custom_url(u) for u in custom_urls[:5]]
        scraped = await asyncio.gather(*scrape_tasks, return_exceptions=True)
        for item in scraped:
            if isinstance(item, SourceItem):
                canon = item.url.split("#")[0].rstrip("/")
                if canon not in seen_urls:
                    seen_urls.add(canon)
                    collected.append(item)
                    used_live = True

    # 2. DDGS news + web + Google News RSS concurrently
    primary_queries = [q for q in queries if q.strip()][:3] or [topic]
    per_query = max(3, min(6, max_results))

    tasks: list[tuple[str, asyncio.Future]] = []
    loop = asyncio.get_running_loop()
    for idx, q in enumerate(primary_queries):
        tasks.append(("news", loop.run_in_executor(None, _ddgs_search_sync, q, per_query, timelimit, "news")))
        if idx == 0:
            tasks.append(("web", loop.run_in_executor(None, _ddgs_search_sync, q, per_query, timelimit, "web")))
        tasks.append(("rss", asyncio.ensure_future(_google_news_rss(q, per_query))))

    results = await asyncio.gather(*(t[1] for t in tasks), return_exceptions=True)
    for (stype, _), res in zip(tasks, results, strict=True):
        if isinstance(res, list) and res:
            used_live = True
            base_rel = 0.88 if stype == "news" else (0.82 if stype == "rss" else 0.78)
            for row in res:
                add_candidate(row, stype, base_rel)

    # Rank by custom_url first, then credibility tier & relevance
    tier_order = {"tier_1": 3, "tier_2": 2, "tier_3": 1}
    collected.sort(
        key=lambda s: (
            1 if s.source_type == "custom_url" else 0,
            tier_order.get(s.credibility_tier, 1),
            s.relevance_score,
        ),
        reverse=True,
    )

    final_sources = collected[: max(max_results, len(custom_urls or []))]
    for i, s in enumerate(final_sources, start=1):
        s.id = i

    return final_sources, used_live
