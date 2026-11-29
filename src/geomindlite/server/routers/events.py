"""SSE event stream route (gateway-core spec)."""

from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from geomindlite.server.state import AppState

router = APIRouter(prefix="/events", tags=["events"])


@router.get("")
async def stream_events(request: Request) -> StreamingResponse:
    state: AppState = request.app.state.core
    queue = state.bus.subscribe()

    async def source():
        async for frame in state.bus.stream(queue):
            yield frame

    return StreamingResponse(
        source(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
