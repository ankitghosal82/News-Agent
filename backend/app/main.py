import logging
import threading
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
from starlette.middleware.sessions import SessionMiddleware

from backend.app.api.routes import public_router, router
from backend.app.core.config import get_settings
from backend.app.core.database import SessionLocal
from backend.app.services.research import recover_queued_sessions

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger(__name__)
_request_times: dict[str, deque[float]] = defaultdict(deque)
_request_lock = threading.Lock()


@asynccontextmanager
async def lifespan(_: FastAPI):
    try:
        with SessionLocal() as database:
            recover_queued_sessions(database)
    except SQLAlchemyError:
        logger.exception("Could not recover queued research sessions at startup")
        raise
    yield


settings = get_settings()
app = FastAPI(
    title=settings.app_name,
    description="A source-linked research newsroom with evidence-aware editorial workflows.",
    version="1.0.0",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)
app.add_middleware(
    SessionMiddleware,
    secret_key=settings.session_secret or "local-development-session-secret",
    same_site="lax",
    https_only=settings.environment.casefold() == "production",
)
app.include_router(public_router)
app.include_router(router)


@app.middleware("http")
async def request_safety(request: Request, call_next):
    login_request = request.url.path == "/api/v1/auth/login" and request.method == "POST"
    research_request = request.url.path.startswith("/api/v1/research") and request.method == "POST"
    if login_request or research_request:
        client_ip = request.client.host if request.client else "unknown"
        category = "login" if login_request else "research"
        now = time.monotonic()
        with _request_lock:
            requests = _request_times[f"{client_ip}:{category}"]
            while requests and now - requests[0] >= 60:
                requests.popleft()
            limit = 5 if login_request else settings.rate_limit_per_minute
            if len(requests) >= limit:
                message = (
                    "Too many sign-in attempts."
                    if login_request
                    else "Too many research requests. Try again shortly."
                )
                return JSONResponse(
                    status_code=429,
                    content={"detail": message},
                    headers={"Retry-After": "60"},
                )
            requests.append(now)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Frame-Options"] = "DENY"
    return response
