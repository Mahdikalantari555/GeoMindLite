"""Health endpoint — unauthenticated, outside /api/v1."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request

from geomindlite import __version__

router = APIRouter(tags=["health"])


@router.get("/health")
async def health(request: Request) -> dict[str, Any]:
    core = request.app.state.core
    workspace = core.workspace
    if workspace is None:
        return {
            "ok": True,
            "version": __version__,
            "project": {
                "configured": False,
                "name": core.project_name,
                "is_default": core.is_default_project,
            },
            # Backward-compatible alias for existing clients.
            "workspace": {"configured": False},
            "search_readiness": "unavailable",
        }
    db = workspace.db
    if db.fts_ready and db.vector_ready:
        readiness = "full"
    elif db.fts_ready:
        readiness = "degraded"
    else:
        readiness = "unavailable"
    project = {
        "configured": True,
        "name": core.project_name,
        "is_default": core.is_default_project,
        "path": str(workspace.root),
        "schema_version": db.schema_version,
        "fts_ready": db.fts_ready,
        "vector_ready": db.vector_ready,
    }
    return {
        "ok": True,
        "version": __version__,
        "project": project,
        # Keep the previous field during the API transition.
        "workspace": {
            "configured": True,
            "path": str(workspace.root),
            "schema_version": db.schema_version,
            "fts_ready": db.fts_ready,
            "vector_ready": db.vector_ready,
        },
        "search_readiness": readiness,
    }
