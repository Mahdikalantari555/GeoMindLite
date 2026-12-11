"""FastAPI application assembly (gateway-core spec).

Conventions wired once: error envelope, request-id middleware, CORS from
environment, loopback-first runner, optional bearer token on /api/v1
(health exempt), jobs + SSE.
"""

from __future__ import annotations

import logging
import os
import uuid
from pathlib import Path
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from geomindlite.server import auth
from geomindlite.server.errors import register_error_handlers
from geomindlite.server.routers import agent as agent_router
from geomindlite.server.routers import analysis as analysis_router
from geomindlite.server.routers import assets as assets_router
from geomindlite.server.routers import basemap as basemap_router
from geomindlite.server.routers import data as data_router
from geomindlite.server.routers import events as events_router
from geomindlite.server.routers import health as health_router
from geomindlite.server.routers import ingest as ingest_router
from geomindlite.server.routers import jobs as jobs_router
from geomindlite.server.routers import rois as rois_router
from geomindlite.server.routers import search as search_router
from geomindlite.server.routers import skills as skills_router
from geomindlite.server.routers import workspace as workspace_router
from geomindlite.server.state import AppState

log = logging.getLogger("geomindlite")

DEFAULT_CORS_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:5174",
    "http://127.0.0.1:5174",
]


def cors_origins() -> list[str]:
    raw = os.environ.get("GEOMINDLITE_CORS_ORIGINS", "").strip()
    if not raw:
        return list(DEFAULT_CORS_ORIGINS)
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    core: AppState = app.state.core
    await core.startup()
    log.info("gateway ready (workspace configured: %s)", core.workspace is not None)
    try:
        yield
    finally:
        await core.shutdown()


class RequestIdMiddleware:
    """Pure ASGI middleware — never buffers (BaseHTTPMiddleware would
    deadlock SSE streaming responses). Echoes or mints x-request-id."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request_id = None
        for key, value in scope.get("headers", []):
            if key == b"x-request-id":
                request_id = value.decode("latin-1")
                break
        request_id = request_id or uuid.uuid4().hex[:12]

        async def send_wrapper(message) -> None:
            if message["type"] == "http.response.start":
                message.setdefault("headers", []).append(
                    (b"x-request-id", request_id.encode("latin-1"))
                )
            await send(message)

        await self.app(scope, receive, send_wrapper)


def create_app() -> FastAPI:
    app = FastAPI(
        title="GeoMindLite",
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
    )
    app.state.core = AppState()

    allowed_hosts = [
        host.strip()
        for host in os.environ.get("GEOMINDLITE_ALLOWED_HOSTS", "127.0.0.1,localhost").split(",")
        if host.strip()
    ]
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins(),
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.add_middleware(RequestIdMiddleware)

    register_error_handlers(app)

    app.include_router(health_router.router)
    # alias under /api so the frontend dev proxy (which forwards /api/* only)
    # can reach health without contacting a second origin
    app.include_router(health_router.router, prefix="/api")

    api = Depends(auth.require_token)
    app.include_router(workspace_router.router, prefix="/api/v1", dependencies=[api])
    app.include_router(rois_router.router, prefix="/api/v1", dependencies=[api])
    app.include_router(basemap_router.router, prefix="/api/v1", dependencies=[api])
    app.include_router(agent_router.router, prefix="/api/v1", dependencies=[api])
    app.include_router(ingest_router.router, prefix="/api/v1", dependencies=[api])
    app.include_router(assets_router.router, prefix="/api/v1", dependencies=[api])
    app.include_router(search_router.router, prefix="/api/v1", dependencies=[api])
    app.include_router(data_router.router, prefix="/api/v1", dependencies=[api])
    app.include_router(jobs_router.router, prefix="/api/v1", dependencies=[api])
    app.include_router(events_router.router, prefix="/api/v1", dependencies=[api])
    app.include_router(analysis_router.router, prefix="/api/v1", dependencies=[api])
    app.include_router(skills_router.router, prefix="/api/v1", dependencies=[api])

    configured_dist = os.environ.get("GEOMINDLITE_WEB_DIST", "").strip()
    web_dist = (
        Path(configured_dist).expanduser().resolve()
        if configured_dist
        else Path(__file__).resolve().parents[3] / "web" / "dist"
    )
    if (web_dist / "index.html").is_file():
        app.mount("/", StaticFiles(directory=web_dist, html=True), name="studio")

    return app


app = create_app()
