"""Ingest routes: POST /ingest → 202 job with staged progress."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from anyio import to_thread
from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field

from geomindlite.errors import GeoLiteError
from geomindlite.ingest.pipeline import ingest_file
from geomindlite.server.state import AppState

log = logging.getLogger("geomindlite.ingest")

router = APIRouter(prefix="/ingest", tags=["ingest"])


class IngestBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str = Field(min_length=1)


def _embedder_for(request: Request):
    """Settings-resolved embedder, cached per workspace process."""
    state: AppState = request.app.state.core
    workspace = state.workspace
    if workspace is None:
        raise GeoLiteError(
            "workspace_not_configured", "Create a workspace first.",
            http_status=409,
        )
    return state.embedder_for(workspace.settings)


# The router-level response: 202 Accepted per gateway-core job convention.
ingest_responses = {202: {"description": "Ingest job accepted"}}


@router.post("", status_code=202, responses=ingest_responses)
async def ingest(body: IngestBody, request: Request) -> dict[str, Any]:
    state: AppState = request.app.state.core
    if state.workspace is None:
        raise GeoLiteError(
            "workspace_not_configured", "Create a workspace first.",
            http_status=409,
        )
    embedder = _embedder_for(request)
    path = Path(body.path)

    async def run(handle) -> dict[str, Any]:
        def work():
            return ingest_file(
                state.workspace,
                path,
                embedder,
                on_progress=handle.set_progress,
            )

        result = await to_thread.run_sync(work)
        return {
            "asset_id": result.asset_id,
            "revision_id": result.revision_id,
            "digest": result.digest,
            "segments": result.segments,
            "reused": result.reused,
        }

    return {"job_id": await state.jobs.submit("ingest", run)}
