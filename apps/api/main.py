"""Overturn FastAPI application factory."""

from __future__ import annotations

import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from apps.api.config import Settings, load_settings
from apps.api.routers import (
    admin,
    alerts,
    auth,
    claims,
    defeaters,
    documents,
    integrations,
    rag,
    research,
    workspaces,
)
from apps.api.services.bootstrap import seed_roles_and_defaults
from packages.core.adapters.factory import build_adapters
from packages.core.db import get_session_factory, init_db
from packages.core.logging_util import configure_logging, get_logger
from packages.monitoring.telemetry import metrics
from packages.security.rate_limit import global_rate_limiter

logger = get_logger("overturn.api")


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or load_settings()
    configure_logging("DEBUG" if cfg.debug else "INFO")

    adapters = build_adapters(
        operating_mode=cfg.operating_mode,
        embedding_provider=cfg.embedding_provider,
        embedding_model=cfg.embedding_model,
        embedding_dim=cfg.embedding_dim,
        ollama_base_url=cfg.ollama_base_url,
        ollama_llm_model=cfg.ollama_llm_model,
        ollama_timeout_seconds=cfg.ollama_timeout_seconds,
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        init_db(cfg.database_url)
        factory = get_session_factory(cfg.database_url)
        with factory() as db:
            seed_roles_and_defaults(db, operating_mode=adapters.operating_mode)
            db.commit()
        Path(cfg.upload_dir).mkdir(parents=True, exist_ok=True)
        logger.info(f"Overturn API started in mode={adapters.operating_mode} db={cfg.database_url}")
        yield
        logger.info("Overturn API shutting down")

    app = FastAPI(
        title="Overturn API",
        description=(
            "Know which past answers a new document just broke. "
            "Proactive RAG Reliability and Knowledge Invalidation Engine powered by the Defeater Index."
        ),
        version="0.1.0",
        lifespan=lifespan,
    )
    app.state.settings = cfg
    app.state.adapters = adapters

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def security_and_rate_limit_middleware(request: Request, call_next):
        t0 = time.perf_counter()
        # Basic rate limiting (skip health/static)
        if request.url.path.startswith("/api/") and request.url.path not in ("/api/v1/health", "/api/v1/ready"):
            client_ip = request.client.host if request.client else "local"
            allowed, remaining = global_rate_limiter.allow(client_ip, limit=cfg.rate_limit_per_minute)
            if not allowed:
                return JSONResponse(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    content={"detail": "Rate limit exceeded. Please slow down."},
                )
        else:
            remaining = cfg.rate_limit_per_minute

        response = await call_next(request)
        elapsed_ms = (time.perf_counter() - t0) * 1000
        metrics.inc("http_requests_total")
        metrics.observe("http_request_ms", elapsed_ms)

        # Security headers
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["X-RateLimit-Remaining"] = str(remaining)
        response.headers["X-Overturn-Mode"] = adapters.operating_mode
        return response

    # Mount API routers
    app.include_router(admin.router)
    app.include_router(auth.router)
    app.include_router(workspaces.router)
    app.include_router(documents.router)
    app.include_router(rag.router)
    app.include_router(claims.router)
    app.include_router(defeaters.router)
    app.include_router(alerts.router)
    app.include_router(research.router)
    app.include_router(integrations.router)

    # Serve built Vite frontend if present, otherwise serve interactive standalone console
    dist_dir = Path("apps/web/dist")
    standalone_html = Path("apps/web/standalone/index.html")
    if dist_dir.is_dir() and (dist_dir / "index.html").is_file():
        app.mount("/assets", StaticFiles(directory=str(dist_dir / "assets")), name="assets")

        @app.get("/", include_in_schema=False)
        def serve_spa_root():
            return FileResponse(dist_dir / "index.html")
    elif standalone_html.is_file():
        @app.get("/", include_in_schema=False)
        def serve_standalone_console():
            return FileResponse(standalone_html)

    return app


app = create_app()
