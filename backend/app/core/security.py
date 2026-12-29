"""Security utilities: SSRF validation, rate limiting, and headers middleware."""

from __future__ import annotations

import ipaddress
import socket
import time
from collections import defaultdict, deque
from urllib.parse import urlparse

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

BLOCKED_HOSTNAMES = {
    "localhost",
    "metadata.google.internal",
    "metadata",
    "kubernetes.default.svc",
}


def validate_public_url(url: str) -> str:
    """Validate that a user-supplied URL is HTTP(S) and resolves only to public IPs."""
    raw = (url or "").strip()
    if not raw:
        raise ValueError("URL cannot be empty")

    parsed = urlparse(raw)
    if parsed.scheme not in {"http", "https"}:
        raise ValueError(f"Unsupported URL scheme '{parsed.scheme}'. Only http and https are allowed.")

    hostname = (parsed.hostname or "").strip().lower()
    if not hostname:
        raise ValueError("URL is missing a hostname")

    if hostname in BLOCKED_HOSTNAMES or hostname.endswith(".local") or hostname.endswith(".internal"):
        raise ValueError(f"Blocked internal hostname: {hostname}")

    # Direct IP literal check
    try:
        ip = ipaddress.ip_address(hostname)
        if _is_disallowed_ip(ip):
            raise ValueError(f"Blocked non-public IP address: {hostname}")
        return raw
    except ValueError as exc:
        if "Blocked non-public" in str(exc):
            raise

    # DNS resolution check (best-effort; fail closed if resolves to private range)
    try:
        addr_info = socket.getaddrinfo(hostname, None)
        for info in addr_info:
            ip_str = info[4][0]
            ip = ipaddress.ip_address(ip_str)
            if _is_disallowed_ip(ip):
                raise ValueError(f"URL hostname resolves to non-public address: {ip_str}")
    except socket.gaierror:
        # Allow through only if caller handles network failure downstream
        pass

    return raw


def _is_disallowed_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


class InMemoryRateLimiter:
    """Simple sliding-window rate limiter per client IP."""

    def __init__(self, requests_per_minute: int = 60) -> None:
        self.limit = max(10, requests_per_minute)
        self.window = 60.0
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, key: str) -> tuple[bool, int]:
        now = time.monotonic()
        bucket = self._hits[key]
        cutoff = now - self.window
        while bucket and bucket[0] < cutoff:
            bucket.popleft()
        if len(bucket) >= self.limit:
            retry_after = max(1, int(self.window - (now - bucket[0])))
            return False, retry_after
        bucket.append(now)
        return True, 0


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Attach standard security headers and request timing."""

    async def dispatch(self, request: Request, call_next) -> Response:  # type: ignore[override]
        start = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = (time.perf_counter() - start) * 1000
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "SAMEORIGIN"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
        response.headers["X-Process-Time-Ms"] = f"{elapsed_ms:.1f}"
        return response
