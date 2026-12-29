"""DispatchOS — FastAPI application factory & entry point."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes import router as api_router
from app.core.config import get_settings
from app.core.logging import logger
from app.core.security import SecurityHeadersMiddleware
from app.db.database import get_db
from app.services.seed import seed_initial_data


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    db = get_db()
    seed_initial_data(db)
    logger.info(
        f"Started {settings.app_name} v{settings.app_version} | "
        f"provider={settings.active_provider()} | model={settings.active_model()} | "
        f"editions={db.count_editions()}"
    )
    yield
    logger.info("Shutting down DispatchOS backend cleanly.")


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "Production-grade Autonomous AI Newsroom API powered by a deterministic "
            "6-agent LangGraph state machine, multi-source verification, SQLite persistence, "
            "live SSE streaming, market telemetry, and dual-voice audio briefings."
        ),
        lifespan=lifespan,
    )

    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(api_router)

    # Serve built Vite frontend in production single-container deployments
    frontend_dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    if frontend_dist.exists():
        resolved_dist = frontend_dist.resolve()
        assets_dir = frontend_dist / "assets"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        @app.get("/", include_in_schema=False)
        async def serve_root():
            return FileResponse(str(resolved_dist / "index.html"))

        @app.get("/{full_path:path}", include_in_schema=False)
        async def serve_spa(full_path: str):
            target = (resolved_dist / full_path).resolve()
            if full_path and target.is_relative_to(resolved_dist) and target.is_file():
                return FileResponse(str(target))
            return FileResponse(str(resolved_dist / "index.html"))

    return app


app = create_app()
