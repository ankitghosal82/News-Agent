import hashlib
import html
import ipaddress
import logging
import re
import socket
import ssl
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from http.client import HTTPResponse
from urllib.parse import urlsplit, urlunsplit

from ddgs import DDGS
from tenacity import retry, stop_after_attempt, wait_exponential

from backend.app.core.config import get_settings

logger = logging.getLogger(__name__)
_TOKEN_RE = re.compile(r"[a-z0-9]{3,}")
_FETCH_LIMIT = 512_000
_TEXT_LIMIT = 3_500


def _tokens(value: str) -> set[str]:
    return set(_TOKEN_RE.findall(value.casefold()))


def _is_possible_duplicate(first: dict, second: dict) -> bool:
    first_title = _tokens(first["title"])
    second_title = _tokens(second["title"])
    if len(first_title) >= 4 and len(second_title) >= 4:
        title_similarity = len(first_title & second_title) / len(first_title | second_title)
        if title_similarity >= 0.82:
            return True
    first_excerpt = _tokens(first["snippet"])
    second_excerpt = _tokens(second["snippet"])
    if len(first_excerpt) >= 12 and len(second_excerpt) >= 12:
        excerpt_similarity = len(first_excerpt & second_excerpt) / len(
            first_excerpt | second_excerpt
        )
        return excerpt_similarity >= 0.9
    return False


def _clean_url(value: str) -> str | None:
    try:
        parsed = urlsplit(value.strip())
        if parsed.scheme.lower() != "https" or not parsed.hostname:
            return None
        if parsed.username or parsed.password or len(value) > 2048:
            return None
        host = parsed.hostname.encode("idna").decode("ascii").lower()
        port = parsed.port
        if port not in (None, 443):
            return None
        return urlunsplit(("https", host, parsed.path or "/", parsed.query, ""))
    except (UnicodeError, ValueError):
        return None


def _stable_id(url: str) -> str:
    return hashlib.sha256(url.encode("utf-8")).hexdigest()[:12]


def search_query(query: str, max_results: int = 5) -> list[dict[str, str]]:
    @retry(
        stop=stop_after_attempt(2),
        wait=wait_exponential(multiplier=0.25, min=0.25, max=1),
        reraise=True,
    )
    def run() -> list[dict[str, str]]:
        return list(DDGS(timeout=12).text(query, max_results=max_results))

    try:
        results = run()
    except Exception as exc:
        logger.warning("Search provider failed for query %r: %s", query, exc)
        raise RuntimeError(f"Search failed for one research query: {exc}") from exc

    normalized = []
    for result in results:
        url = _clean_url(str(result.get("href") or result.get("url") or ""))
        title = str(result.get("title") or "").strip()[:300]
        snippet = str(result.get("body") or result.get("snippet") or "").strip()[:1800]
        if not url or not title or not snippet:
            continue
        normalized.append(
            {
                "id": _stable_id(url),
                "title": title,
                "url": url,
                "domain": urlsplit(url).hostname or "",
                "snippet": snippet,
                "published_at": str(result.get("date") or "")[:80] or None,
            }
        )
    return normalized


def _public_address(host: str, port: int) -> list[str]:
    records = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    addresses = {record[4][0] for record in records}
    if not addresses:
        raise ValueError("Source hostname did not resolve.")
    for address in addresses:
        parsed = ipaddress.ip_address(address)
        if not parsed.is_global:
            raise ValueError("Source hostname resolved to a non-public address.")
    return sorted(addresses)


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._blocked_depth = 0
        self._in_title = False
        self.title_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style", "noscript", "svg", "iframe", "template"}:
            self._blocked_depth += 1
        if tag == "title":
            self._in_title = True
        if tag in {"p", "br", "li", "h1", "h2", "h3", "article", "section"}:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "noscript", "svg", "iframe", "template"}:
            self._blocked_depth = max(0, self._blocked_depth - 1)
        if tag == "title":
            self._in_title = False

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title_parts.append(data)
        if not self._blocked_depth:
            self.parts.append(data)


def fetch_public_page(url: str) -> tuple[str, str] | None:
    safe_url = _clean_url(url)
    if not safe_url:
        return None
    parsed = urlsplit(safe_url)
    host = parsed.hostname
    if not host:
        return None
    try:
        addresses = _public_address(host, 443)
        raw_socket = socket.create_connection((addresses[0], 443), timeout=4)
        with ssl.create_default_context().wrap_socket(
            raw_socket, server_hostname=host
        ) as connection:
            request_path = parsed.path or "/"
            if parsed.query:
                request_path += f"?{parsed.query}"
            host_header = f"[{host}]" if ":" in host else host
            request = (
                f"GET {request_path} HTTP/1.1\r\n"
                f"Host: {host_header}\r\n"
                "User-Agent: NewsroomResearchBot/1.0\r\n"
                "Accept: text/html,text/plain;q=0.9\r\n"
                "Accept-Encoding: identity\r\n"
                "Connection: close\r\n\r\n"
            )
            connection.sendall(request.encode("ascii", errors="ignore"))
            response = HTTPResponse(connection)
            response.begin()
            content_type = response.getheader("Content-Type", "").lower()
            if response.status != 200 or not (
                "text/html" in content_type or "text/plain" in content_type
            ):
                return None
            if response.getheader("Content-Encoding", "identity").lower() not in {
                "identity",
                "",
            }:
                return None
            body = response.read(_FETCH_LIMIT + 1)
            if len(body) > _FETCH_LIMIT:
                body = body[:_FETCH_LIMIT]
            charset_match = re.search(r"charset=([\w-]+)", content_type)
            encoding = charset_match.group(1) if charset_match else "utf-8"
            decoded = body.decode(encoding, errors="replace")
            if "text/plain" in content_type:
                return "", html.unescape(decoded[:_TEXT_LIMIT])
            extractor = _TextExtractor()
            extractor.feed(decoded)
            title = " ".join(" ".join(extractor.title_parts).split())[:300]
            content = " ".join(" ".join(extractor.parts).split())[:_TEXT_LIMIT]
            return title, content
    except (OSError, ValueError, ssl.SSLError, UnicodeError) as exc:
        logger.info("Source page unavailable for %s: %s", safe_url, exc)
        return None


def _source_quality(domain: str) -> tuple[str, float, str]:
    host = domain.lower().removeprefix("www.")
    if host.endswith(".gov") or host.endswith(".gov.uk") or host.endswith(".edu"):
        return (
            "primary",
            0.9,
            "Government or academic domain; domain-based heuristic, not a fact check.",
        )
    if host in {"reuters.com", "apnews.com", "bbc.com", "bbc.co.uk", "npr.org"}:
        return "news", 0.78, "Established newsroom domain; domain-based heuristic."
    if any(part in host for part in ("blog.", "medium.com", "substack.com")):
        return (
            "commentary",
            0.48,
            "Commentary or publishing platform; author credentials need review.",
        )
    return "other", 0.58, "General web source; review publisher and author before relying on it."


def evaluate_sources(
    sources: list[dict[str, str]],
    topic: str,
) -> list[dict]:
    unique: dict[str, dict[str, str]] = {}
    for source in sources:
        unique.setdefault(source["url"], source)
    candidates = list(unique.values())[: get_settings().max_sources]

    if get_settings().fetch_source_pages:
        with ThreadPoolExecutor(max_workers=4) as executor:
            fetched = list(
                executor.map(lambda source: fetch_public_page(source["url"]), candidates)
            )
    else:
        fetched = [None] * len(candidates)

    topic_terms = _tokens(topic)
    evaluated = []
    for source, page in zip(candidates, fetched, strict=True):
        kind, quality, reason = _source_quality(source["domain"])
        searchable = f"{source['title']} {source['snippet']}"
        overlap = len(topic_terms & _tokens(searchable))
        relevance = overlap / max(1, len(topic_terms))
        content = page[1] if page and page[1] else ""
        content_status = "page fetched" if content else "snippet only"
        evaluated.append(
            {
                **source,
                "content": content,
                "content_status": content_status,
                "source_kind": kind,
                "quality_score": quality,
                "quality_reason": reason,
                "relevance_score": round(min(relevance, 1.0), 2),
                "possible_duplicate_of": None,
            }
        )

    for index, source in enumerate(evaluated):
        for earlier in evaluated[:index]:
            if _is_possible_duplicate(source, earlier):
                source["possible_duplicate_of"] = earlier["id"]
                break

    return sorted(
        evaluated,
        key=lambda item: (item["relevance_score"], item["quality_score"]),
        reverse=True,
    )
