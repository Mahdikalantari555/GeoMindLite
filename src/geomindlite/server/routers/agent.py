"""Agent routes: SSE chat, conversations, tools, plugin reload."""

from __future__ import annotations

import json
import uuid
from collections.abc import AsyncIterator
from functools import partial
from typing import Any

from anyio import to_thread
from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from geomindlite.agent.core import ToolRegistry, run_chat
from geomindlite.errors import GeoLiteError
from geomindlite.server.state import AppState

router = APIRouter(prefix="/agent", tags=["agent"])


class ChatBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str = Field(min_length=1)
    conversation_id: str | None = None


def _require_state(request: Request) -> AppState:
    state: AppState = request.app.state.core
    if state.workspace is None:
        raise GeoLiteError(
            "workspace_not_configured", "Create a workspace first.",
            http_status=409,
        )
    return state


def _registry(state: AppState, workspace) -> ToolRegistry:
    registry = getattr(state, "_agent_registry", None)
    if registry is None:
        registry = ToolRegistry(workspace)
        state._agent_registry = registry  # noqa: SLF001 — process-level cache
    return registry


@router.post("/chat")
async def chat(body: ChatBody, request: Request) -> StreamingResponse:
    state = _require_state(request)
    workspace = state.workspace
    assert workspace is not None
    conversation_id = body.conversation_id or uuid.uuid4().hex[:16]

    def ensure_conversation(conn) -> None:
        row = conn.execute(
            "SELECT id FROM conversation WHERE id = ?", (conversation_id,)
        ).fetchone()
        if row is None:
            conn.execute(
                "INSERT INTO conversation (id, title) VALUES (?, ?)",
                (conversation_id, body.message[:80]),
            )

    await to_thread.run_sync(lambda: workspace.db.write(ensure_conversation))
    registry = _registry(state, workspace)

    async def stream() -> AsyncIterator[str]:
        async for event in run_chat(
            state, workspace, conversation_id, body.message, registry=registry
        ):
            yield f"data: {json.dumps(event, ensure_ascii=False, default=str)}\n\n"

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/conversations")
async def conversations(request: Request) -> dict[str, Any]:
    state = _require_state(request)

    def query(conn):
        rows = conn.execute(
            "SELECT id, title, created_at FROM conversation"
            " ORDER BY created_at DESC, id DESC LIMIT 100"
        ).fetchall()
        return [
            {"id": r["id"], "title": r["title"], "created_at": r["created_at"]}
            for r in rows
        ]

    return {"conversations": await state.read(query)}


@router.get("/conversations/{conversation_id}")
async def conversation_detail(
    conversation_id: str, request: Request
) -> dict[str, Any]:
    state = _require_state(request)

    def query(conn):
        row = conn.execute(
            "SELECT id, title, created_at FROM conversation WHERE id = ?",
            (conversation_id,),
        ).fetchone()
        if row is None:
            raise GeoLiteError(
                "conversation_not_found",
                f"No conversation {conversation_id}.",
                http_status=404,
            )
        turns = conn.execute(
            "SELECT role, content, tool_calls, created_at FROM turn"
            " WHERE conversation_id = ? ORDER BY created_at, rowid",
            (conversation_id,),
        ).fetchall()
        return {
            "id": row["id"],
            "title": row["title"],
            "created_at": row["created_at"],
            "turns": [
                {
                    "role": t["role"],
                    "content": t["content"],
                    "tool_calls": json.loads(t["tool_calls"] or "[]"),
                    "created_at": t["created_at"],
                }
                for t in turns
            ],
        }

    return await state.read(query)


@router.get("/tools")
async def list_tools(request: Request) -> dict[str, Any]:
    state = _require_state(request)
    registry = _registry(state, state.workspace)
    return {"tools": registry.names()}


@router.post("/tools/reload")
async def reload_tools(request: Request) -> dict[str, Any]:
    state = _require_state(request)
    registry = _registry(state, state.workspace)
    await to_thread.run_sync(partial(registry.reload, state.workspace))
    return {"tools": registry.names()}
