"""Agent routes: SSE chat, conversations, tools, plugin reload."""

from __future__ import annotations

import asyncio
import json
import time
import uuid
from collections.abc import AsyncIterator
from functools import partial
from typing import Any, Literal

from anyio import to_thread
from fastapi import APIRouter, Query, Request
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
    """Start a durable Agent run; the HTTP stream is only a subscriber."""
    state = _require_state(request)
    workspace = state.workspace
    assert workspace is not None
    conversation_id = body.conversation_id or uuid.uuid4().hex[:16]
    run_id = uuid.uuid4().hex[:16]
    now = time.time()

    def ensure_conversation(conn) -> None:
        conn.execute(
            "INSERT OR IGNORE INTO conversation (id, title) VALUES (?, ?)",
            (conversation_id, body.message[:80]),
        )
        conn.execute(
            "INSERT INTO agent_run (run_id,conversation_id,status,created_at,updated_at) "
            "VALUES (?,?,'pending',?,?)",
            (run_id, conversation_id, now, now),
        )

    await state.write(ensure_conversation)
    registry = _registry(state, workspace)
    queue = state.bus.subscribe()

    async def persist_event(event: dict[str, Any]) -> None:
        safe = dict(event)
        if safe.get("type") == "tool_call":
            arguments = safe.get("arguments")
            safe["arguments"] = {
                "parameter_names": list(arguments)[:20]
            } if isinstance(arguments, dict) else {}
        elif safe.get("type") == "tool_result" and isinstance(safe.get("result"), str):
            safe["result"] = safe["result"][:500]

        def append(conn):
            conn.execute(
                "UPDATE agent_run SET last_sequence=last_sequence+1,updated_at=? WHERE run_id=?",
                (time.time(), run_id),
            )
            row = conn.execute(
                "SELECT last_sequence FROM agent_run WHERE run_id=?", (run_id,)
            ).fetchone()
            sequence = int(row["last_sequence"])
            conn.execute(
                "INSERT INTO agent_run_event (run_id,sequence,event_type,payload,created_at) "
                "VALUES (?,?,?,?,?)",
                (run_id, sequence, str(safe.get("type", "event")),
                 json.dumps(safe, ensure_ascii=False, default=str), time.time()),
            )
            return sequence

        sequence = await state.write(append)
        payload = {**safe, "run_id": run_id, "sequence": sequence}
        state.bus.publish({
            "type": "agent_run", "run_id": run_id,
            "sequence": sequence, "payload": payload,
        })

    async def execute(handle) -> dict[str, str]:
        await state.write(lambda conn: conn.execute(
            "UPDATE agent_run SET status='running',updated_at=? WHERE run_id=?",
            (time.time(), run_id),
        ))
        await persist_event({"type": "status", "stage": "starting"})
        failed = False
        try:
            async for event in run_chat(
                state, workspace, conversation_id, body.message,
                registry=registry, run_id=run_id,
            ):
                failed = failed or event.get("type") == "error"
                if event.get("type") == "done":
                    terminal_status = "failed" if failed else "completed"
                    error_code = "agent_failed" if failed else None
                    def mark_terminal(conn, status=terminal_status, code=error_code):
                        conn.execute(
                            "UPDATE agent_run SET status=?,error_code=?,updated_at=? "
                            "WHERE run_id=?",
                            (status, code, time.time(), run_id),
                        )

                    await state.write(mark_terminal)
                await persist_event(event)
        except asyncio.CancelledError:
            await state.write(lambda conn: conn.execute(
                "UPDATE agent_run SET status='cancelled',error_code='run_cancelled',updated_at=? "
                "WHERE run_id=?", (time.time(), run_id),
            ))
            await persist_event({"type": "error", "code": "run_cancelled"})
            await persist_event({"type": "done", "conversation_id": conversation_id})
            raise
        except Exception:
            await state.write(lambda conn: conn.execute(
                "UPDATE agent_run SET status='failed',error_code='agent_failed',updated_at=? "
                "WHERE run_id=?", (time.time(), run_id),
            ))
            raise
        status = "failed" if failed else "completed"
        return {"run_id": run_id, "status": status}

    try:
        await state.jobs.submit("agent-run", execute, job_id=run_id)
    except Exception:
        state.bus.unsubscribe(queue)
        await state.write(lambda conn: conn.execute(
            "UPDATE agent_run SET status='failed',error_code='run_submit_failed',updated_at=? "
            "WHERE run_id=?", (time.time(), run_id),
        ))
        raise

    async def stream() -> AsyncIterator[str]:
        try:
            while True:
                item = await queue.get()
                if item.get("type") != "agent_run" or item.get("run_id") != run_id:
                    continue
                payload = item["payload"]
                yield f"data: {json.dumps(payload, ensure_ascii=False, default=str)}\n\n"
                if payload.get("type") == "done":
                    break
        finally:
            state.bus.unsubscribe(queue)

    return StreamingResponse(
        stream(), media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


class MemoryProposalBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    content: str = Field(min_length=1, max_length=2000)
    category: str = Field(default="general", min_length=1, max_length=50)
    rationale: str = Field(default="", max_length=500)
    conversation_id: str | None = None
    source_run_id: str | None = None


class MemoryUpdateBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    content: str | None = Field(default=None, min_length=1, max_length=2000)
    category: str | None = Field(default=None, min_length=1, max_length=50)
    status: Literal["active", "disabled"] | None = None


@router.get("/memories")
async def list_memories(request: Request, include_disabled: bool = True):
    state = _require_state(request)
    rows = await state.read(lambda conn: [
        dict(row) for row in conn.execute(
            "SELECT id,category,content,status,source_run_id,source_conversation_id,"
            "created_at,updated_at FROM memory_item "
            + ("" if include_disabled else "WHERE status='active' ")
            + "ORDER BY updated_at DESC LIMIT 500"
        ).fetchall()
    ])
    return {"memories": rows}


@router.patch("/memories/{memory_id}")
async def update_memory(memory_id: str, body: MemoryUpdateBody, request: Request):
    state = _require_state(request)

    def update(conn):
        row = conn.execute("SELECT * FROM memory_item WHERE id=?", (memory_id,)).fetchone()
        if row is None:
            raise GeoLiteError("memory_not_found", "Memory was not found.", http_status=404)
        content = body.content.strip() if body.content is not None else row["content"]
        category = body.category.strip() if body.category is not None else row["category"]
        if not content or not category:
            raise GeoLiteError("invalid_memory", "Memory content and category cannot be blank.")
        status = body.status or row["status"]
        conn.execute(
            "UPDATE memory_item SET content=?,category=?,status=?,updated_at=? WHERE id=?",
            (content, category, status, time.time(), memory_id),
        )
        return dict(conn.execute("SELECT * FROM memory_item WHERE id=?", (memory_id,)).fetchone())

    return await state.write(update)


@router.delete("/memories/{memory_id}")
async def delete_memory(memory_id: str, request: Request):
    state = _require_state(request)

    def delete(conn):
        cursor = conn.execute("DELETE FROM memory_item WHERE id=?", (memory_id,))
        if cursor.rowcount == 0:
            raise GeoLiteError("memory_not_found", "Memory was not found.", http_status=404)
        return {"deleted": memory_id}

    return await state.write(delete)


@router.get("/memory-proposals")
async def list_memory_proposals(
    request: Request, status: Literal["pending", "approved", "rejected"] | None = None
):
    state = _require_state(request)
    rows = await state.read(lambda conn: [
        dict(row) for row in conn.execute(
            "SELECT * FROM memory_proposal "
            + ("WHERE status=? " if status else "")
            + "ORDER BY created_at DESC LIMIT 500",
            (status,) if status else (),
        ).fetchall()
    ])
    return {"proposals": rows}


@router.post("/memory-proposals", status_code=201)
async def create_memory_proposal(body: MemoryProposalBody, request: Request):
    state = _require_state(request)
    content = body.content.strip()
    category = body.category.strip()
    if not content or not category:
        raise GeoLiteError("invalid_memory", "Memory content and category cannot be blank.")
    proposal_id = uuid.uuid4().hex[:16]
    created_at = time.time()

    def create(conn):
        if body.conversation_id and conn.execute(
            "SELECT 1 FROM conversation WHERE id=?", (body.conversation_id,)
        ).fetchone() is None:
            raise GeoLiteError(
                "conversation_not_found", "Conversation was not found.", http_status=404
            )
        if body.source_run_id and conn.execute(
            "SELECT 1 FROM agent_run WHERE run_id=?", (body.source_run_id,)
        ).fetchone() is None:
            raise GeoLiteError("run_not_found", "Agent run was not found.", http_status=404)
        conn.execute(
            "INSERT INTO memory_proposal "
            "(id,category,content,rationale,status,source_run_id,"
            "source_conversation_id,created_at) "
            "VALUES (?,?,?,?,'pending',?,?,?)",
            (
                proposal_id, category, content, body.rationale.strip(),
                body.source_run_id, body.conversation_id, created_at,
            ),
        )
        return dict(conn.execute(
            "SELECT * FROM memory_proposal WHERE id=?", (proposal_id,)
        ).fetchone())

    return await state.write(create)


@router.post("/memory-proposals/{proposal_id}/approve")
async def approve_memory_proposal(proposal_id: str, request: Request):
    state = _require_state(request)
    memory_id = uuid.uuid4().hex[:16]
    now = time.time()

    def approve(conn):
        proposal = conn.execute(
            "SELECT * FROM memory_proposal WHERE id=?", (proposal_id,)
        ).fetchone()
        if proposal is None:
            raise GeoLiteError(
                "proposal_not_found", "Memory proposal was not found.", http_status=404
            )
        if proposal["status"] != "pending":
            raise GeoLiteError(
                "proposal_resolved", "Memory proposal is already resolved.", http_status=409
            )
        conn.execute(
            "INSERT INTO memory_item "
            "(id,category,content,status,source_run_id,source_conversation_id,"
            "created_at,updated_at) "
            "VALUES (?,?,?,'active',?,?,?,?)",
            (
                memory_id, proposal["category"], proposal["content"],
                proposal["source_run_id"], proposal["source_conversation_id"], now, now,
            ),
        )
        conn.execute(
            "UPDATE memory_proposal SET status='approved',memory_id=?,resolved_at=? WHERE id=?",
            (memory_id, now, proposal_id),
        )
        return dict(conn.execute(
            "SELECT * FROM memory_item WHERE id=?", (memory_id,)
        ).fetchone())

    return await state.write(approve)


@router.post("/memory-proposals/{proposal_id}/reject")
async def reject_memory_proposal(proposal_id: str, request: Request):
    state = _require_state(request)

    def reject(conn):
        row = conn.execute(
            "SELECT status FROM memory_proposal WHERE id=?", (proposal_id,)
        ).fetchone()
        if row is None:
            raise GeoLiteError(
                "proposal_not_found", "Memory proposal was not found.", http_status=404
            )
        if row["status"] != "pending":
            raise GeoLiteError(
                "proposal_resolved", "Memory proposal is already resolved.", http_status=409
            )
        conn.execute(
            "UPDATE memory_proposal SET status='rejected',resolved_at=? WHERE id=?",
            (time.time(), proposal_id),
        )
        return {"proposal_id": proposal_id, "status": "rejected"}

    return await state.write(reject)


@router.get("/runs")
async def list_runs(
    request: Request, limit: int = Query(default=50, ge=1, le=200)
) -> dict[str, Any]:
    state = _require_state(request)
    rows = await state.read(lambda conn: [
        dict(row) for row in conn.execute(
            "SELECT run_id,conversation_id,status,error_code,last_sequence,created_at,updated_at "
            "FROM agent_run ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
    ])
    return {"runs": rows}


@router.get("/runs/{run_id}")
async def get_run(run_id: str, request: Request) -> dict[str, Any]:
    state = _require_state(request)
    row = await state.read(lambda conn: conn.execute(
        "SELECT run_id,conversation_id,status,error_code,last_sequence,created_at,updated_at "
        "FROM agent_run WHERE run_id=?", (run_id,)
    ).fetchone())
    if row is None:
        raise GeoLiteError("run_not_found", "Agent run was not found.", http_status=404)
    return dict(row)


@router.get("/runs/{run_id}/events")
async def replay_run_events(
    run_id: str,
    request: Request,
    after: int = Query(default=0, ge=0),
    limit: int = Query(default=500, ge=1, le=1000),
) -> StreamingResponse:
    state = _require_state(request)
    queue = state.bus.subscribe()
    run, rows = await state.read(lambda conn: (
        conn.execute(
            "SELECT status FROM agent_run WHERE run_id=?", (run_id,)
        ).fetchone(),
        [dict(row) for row in conn.execute(
            "SELECT sequence,payload FROM agent_run_event "
            "WHERE run_id=? AND sequence>? ORDER BY sequence LIMIT ?",
            (run_id, after, limit),
        ).fetchall()],
    ))
    if run is None:
        state.bus.unsubscribe(queue)
        raise GeoLiteError("run_not_found", "Agent run was not found.", http_status=404)

    async def source() -> AsyncIterator[str]:
        last = after
        try:
            for row in rows:
                last = int(row["sequence"])
                payload = json.loads(row["payload"])
                payload.update({"run_id": run_id, "sequence": last})
                yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
            replay_finished = bool(rows) and json.loads(rows[-1]["payload"]).get("type") == "done"
            terminal = ("completed", "failed", "cancelled", "interrupted")
            if replay_finished or run["status"] in terminal:
                return
            while True:
                item = await queue.get()
                if item.get("type") != "agent_run" or item.get("run_id") != run_id:
                    continue
                sequence = int(item["sequence"])
                if sequence <= last:
                    continue
                last = sequence
                payload = item["payload"]
                yield f"data: {json.dumps(payload, ensure_ascii=False, default=str)}\n\n"
                if payload.get("type") == "done":
                    break
        finally:
            state.bus.unsubscribe(queue)

    return StreamingResponse(
        source(), media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/runs/{run_id}/cancel")
async def cancel_run(run_id: str, request: Request) -> dict[str, Any]:
    state = _require_state(request)
    run = await state.jobs.cancel(run_id)
    if run is None:
        raise GeoLiteError("run_not_found", "Agent run was not found.", http_status=404)

    def finalize_unstarted(conn):
        row = conn.execute(
            "SELECT conversation_id,status,last_sequence FROM agent_run WHERE run_id=?",
            (run_id,),
        ).fetchone()
        if row is None or row["status"] != "pending":
            return []
        sequence = int(row["last_sequence"])
        payloads = []
        for event in (
            {"type": "error", "code": "run_cancelled"},
            {"type": "done", "conversation_id": row["conversation_id"]},
        ):
            sequence += 1
            payload = {**event, "run_id": run_id, "sequence": sequence}
            conn.execute(
                "INSERT INTO agent_run_event (run_id,sequence,event_type,payload,created_at) "
                "VALUES (?,?,?,?,?)",
                (run_id, sequence, event["type"],
                 json.dumps(event, ensure_ascii=False), time.time()),
            )
            payloads.append(payload)
        conn.execute(
            "UPDATE agent_run SET status='cancelled',error_code='run_cancelled',"
            "last_sequence=?,updated_at=? WHERE run_id=?",
            (sequence, time.time(), run_id),
        )
        return payloads

    payloads = await state.write(finalize_unstarted)
    for payload in payloads:
        state.bus.publish({
            "type": "agent_run", "run_id": run_id,
            "sequence": payload["sequence"], "payload": payload,
        })
    return {"run_id": run_id, "status": run["status"], "error_code": run["error_code"]}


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
