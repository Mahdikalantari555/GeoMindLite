"""Job inspection route (gateway-core spec)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query, Request

from geomindlite.errors import GeoLiteError
from geomindlite.server.state import AppState

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.get("")
async def list_jobs(
    request: Request, limit: int = Query(default=50, ge=1, le=200)
) -> dict[str, Any]:
    state: AppState = request.app.state.core
    return {"jobs": state.jobs.snapshot()[:limit]}


@router.get("/{job_id}")
async def get_job(job_id: str, request: Request) -> dict[str, Any]:
    state: AppState = request.app.state.core
    job = state.jobs.get(job_id)
    if job is None:
        raise GeoLiteError("job_not_found", f"No job {job_id}.", http_status=404)
    return job
