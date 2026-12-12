"""Agent routes: SSE chat, conversations, tools, plugin reload."""

from __future__ import annotations

import asyncio
import json
import re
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


def _sanitize_tool_value(value: Any, depth: int = 0) -> Any:
    if depth > 4:
        return "[truncated]"
    if isinstance(value, dict):
        hidden = {
            "path", "file_path", "filepath", "source_path", "sourcepath",
            "directory", "directory_path", "directorypath", "workspace_path",
            "workspacepath", "workspace_root", "root", "root_path",
            "absolute_path", "absolutepath", "output_path", "outputpath",
            "cache_path", "cache_dir", "local_path", "db_path",
            "database_path", "token", "access_token", "refresh_token",
            "secret", "client_secret", "api_key", "apikey", "password",
            "authorization", "headers",
        }
        sanitized = {}
        for key, item in list(value.items())[:30]:
            key_text = str(key)
            normalized = re.sub(
                r"(?<!^)(?=[A-Z])", "_", key_text
            ).lower().replace("-", "_")
            if normalized not in hidden:
                sanitized[key_text[:80]] = _sanitize_tool_value(item, depth + 1)
        return sanitized
    if isinstance(value, (list, tuple)):
        return [_sanitize_tool_value(item, depth + 1) for item in value[:20]]
    if isinstance(value, str):
        redacted = re.sub(
            r"(?<![A-Za-z0-9:/])/(?:[^\s\"'<>]+/)*[^\s\"'<>]*",
            "[redacted-path]",
            value,
        )
        redacted = re.sub(
            r"(?<![A-Za-z0-9])([A-Za-z]:\\(?:[^\s\\]+\\)*[^\s\\]*)",
            "[redacted-path]",
            redacted,
        )
        return redacted[:500]
    if value is None or isinstance(value, (int, float, bool)):
        return value
    return f"[{type(value).__name__}]"

def _sanitize_tool_result(value: Any) -> str:
    if not isinstance(value, str):
        sanitized = _sanitize_tool_value(value)
    else:
        try:
            parsed = json.loads(value)
        except (TypeError, ValueError):
            return value[:500]
        sanitized = _sanitize_tool_value(parsed)
    encoded = json.dumps(sanitized, ensure_ascii=False, separators=(",", ":"), default=str)
    if len(encoded) <= 500:
        return encoded
    if isinstance(sanitized, dict):
        compact = {
            key: sanitized[key]
            for key in ("job_id", "status", "error", "error_code")
            if key in sanitized
        }
        compact["truncated"] = True
        return json.dumps(compact, ensure_ascii=False, separators=(",", ":"))
    return json.dumps({"truncated": True})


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


class UIChatBody(BaseModel):
    model_config = ConfigDict(extra="ignore")
    messages: list[dict[str, Any]] = Field(default_factory=list)
    conversation_id: str | None = None


async def _start_agent_run(
    state: AppState, body: ChatBody
) -> tuple[str, str, asyncio.Queue]:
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
        safe = {**event, "timestamp": event.get("timestamp", time.time())}
        if safe.get("type") == "tool_call":
            arguments = safe.get("arguments")
            safe["arguments"] = {
                "parameter_names": list(arguments)[:20]
            } if isinstance(arguments, dict) else {}
        elif safe.get("type") == "tool_result":
            safe["result"] = _sanitize_tool_result(safe.get("result"))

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
        failed = False

        async def persist_done_once() -> None:
            exists = await state.read(lambda conn: conn.execute(
                "SELECT 1 FROM agent_run_event WHERE run_id=? AND event_type='done' LIMIT 1",
                (run_id,),
            ).fetchone())
            if exists is None:
                await persist_event({"type": "done", "conversation_id": conversation_id})

        async def expire_pending_approvals() -> None:
            pending = await state.read(lambda conn: [
                dict(row) for row in conn.execute(
                    "SELECT id,tool_name FROM agent_approval "
                    "WHERE run_id=? AND status='pending'",
                    (run_id,),
                ).fetchall()
            ])
            for approval in pending:
                approval_id = approval["id"]
                changed = await state.write(lambda conn, approval_id=approval_id: conn.execute(
                    "UPDATE agent_approval SET status='expired',resolved_at=? "
                    "WHERE id=? AND status='pending'",
                    (time.time(), approval_id),
                ).rowcount)
                if changed:
                    await persist_event({
                        "type": "approval_resolved",
                        "approval_id": approval["id"],
                        "tool_name": approval["tool_name"],
                        "status": "expired",
                    })

        try:
            await state.write(lambda conn: conn.execute(
                "UPDATE agent_run SET status='running',updated_at=? "
                "WHERE run_id=? AND status='pending'",
                (time.time(), run_id),
            ))
            await persist_event({"type": "status", "stage": "submitted"})
            async for event in run_chat(
                state, workspace, conversation_id, body.message,
                registry=registry, run_id=run_id,
            ):
                failed = failed or event.get("type") == "error"
                await persist_event(event)
                if event.get("type") == "done":
                    terminal_status = "failed" if failed else "completed"
                    error_code = "agent_failed" if failed else None

                    def mark_terminal(conn, status=terminal_status, code=error_code):
                        conn.execute(
                            "UPDATE agent_run SET status=?,error_code=?,updated_at=? "
                            "WHERE run_id=? AND status IN ('pending','running')",
                            (status, code, time.time(), run_id),
                        )

                    await state.write(mark_terminal)
        except asyncio.CancelledError:
            def cancel_if_active(conn) -> str:
                conn.execute(
                    "UPDATE agent_run SET status='cancelled',"
                    "error_code='run_cancelled',updated_at=? "
                    "WHERE run_id=? AND status IN ('pending','running')",
                    (time.time(), run_id),
                )
                row = conn.execute(
                    "SELECT status FROM agent_run WHERE run_id=?", (run_id,)
                ).fetchone()
                return str(row["status"]) if row else "missing"

            final_status = await state.write(cancel_if_active)
            if final_status == "cancelled":
                await expire_pending_approvals()
                await persist_event({"type": "status", "stage": "cancelled"})
                exists = await state.read(lambda conn: conn.execute(
                    "SELECT 1 FROM agent_run_event WHERE run_id=? "
                    "AND event_type='error' AND payload LIKE '%run_cancelled%' LIMIT 1",
                    (run_id,),
                ).fetchone())
                if exists is None:
                    await persist_event({"type": "error", "code": "run_cancelled"})
                await persist_done_once()
                raise
            # A cancellation can race with normal completion. Do not overwrite
            # a terminal result or report a completed run as cancelled.
            await persist_done_once()
            return {"run_id": run_id, "status": final_status}
        except Exception:
            await state.write(lambda conn: conn.execute(
                "UPDATE agent_run SET status='failed',error_code='agent_failed',updated_at=? "
                "WHERE run_id=? AND status IN ('pending','running')",
                (time.time(), run_id),
            ))
            await expire_pending_approvals()
            raise

        status = "failed" if failed else "completed"
        return {"run_id": run_id, "status": status}

    submission = asyncio.create_task(
        state.jobs.submit("agent-run", execute, job_id=run_id)
    )
    try:
        await asyncio.shield(submission)
    except asyncio.CancelledError:
        # A disconnected HTTP client must not cancel durable run submission.
        state.bus.unsubscribe(queue)
        try:
            await asyncio.shield(submission)
        except Exception:
            await state.write(lambda conn: conn.execute(
                "UPDATE agent_run SET status='failed',"
                "error_code='run_submit_failed',updated_at=? "
                "WHERE run_id=? AND status IN ('pending','running')",
                (time.time(), run_id),
            ))
        raise
    except Exception:
        state.bus.unsubscribe(queue)
        await state.write(lambda conn: conn.execute(
            "UPDATE agent_run SET status='failed',error_code='run_submit_failed',updated_at=? "
            "WHERE run_id=? AND status IN ('pending','running')",
            (time.time(), run_id),
        ))
        raise
    return conversation_id, run_id, queue


@router.post("/chat")
async def chat(body: ChatBody, request: Request) -> StreamingResponse:
    """Legacy SSE endpoint retained for existing clients."""
    state = _require_state(request)
    conversation_id, run_id, queue = await _start_agent_run(state, body)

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


@router.post("/ui-chat")
async def ui_chat(body: UIChatBody, request: Request) -> StreamingResponse:
    """Vercel AI SDK UI-message stream adapter over the durable Python Agent runtime."""
    state = _require_state(request)
    last_user = next(
        (message for message in reversed(body.messages) if message.get("role") == "user"),
        None,
    )
    parts = last_user.get("parts", []) if last_user else []
    message_text = "".join(
        str(part.get("text", ""))
        for part in parts
        if isinstance(part, dict) and part.get("type") == "text"
    ).strip()
    if not message_text:
        raise GeoLiteError(
            "empty_message", "A non-empty user text message is required.", http_status=400
        )

    conversation_id, run_id, queue = await _start_agent_run(
        state, ChatBody(message=message_text, conversation_id=body.conversation_id)
    )

    def frame(chunk: dict[str, Any]) -> str:
        return f"data: {json.dumps(chunk, ensure_ascii=False, default=str)}\n\n"

    async def stream() -> AsyncIterator[str]:
        text_id = f"text-{run_id}"
        current_text_id = text_id
        current_text_segment = ""
        last_text_segment = ""
        cancelled = False
        failed = False
        try:
            yield frame({"type": "start", "messageId": run_id})
            yield frame({"type": "start-step"})
            yield frame({"type": "data-run", "data": {"run_id": run_id}})
            yield frame({
                "type": "data-conversation",
                "data": {"conversation_id": conversation_id},
            })
            while True:
                item = await queue.get()
                if item.get("type") != "agent_run" or item.get("run_id") != run_id:
                    continue
                event = item["payload"]
                kind = event.get("type")
                if kind == "status":
                    yield frame({"type": "data-agent-status", "data": event})
                elif kind == "tool_call":
                    yield frame({"type": "data-tool-call", "data": event})
                elif kind == "tool_result":
                    yield frame({"type": "data-tool-result", "data": event})
                elif kind == "memory_proposal":
                    yield frame({"type": "data-memory-proposal", "data": event})
                elif kind == "approval_required":
                    yield frame({"type": "data-approval-required", "data": event})
                elif kind == "approval_resolved":
                    yield frame({"type": "data-approval-resolved", "data": event})
                elif kind == "map_action":
                    yield frame({"type": "data-map-action", "data": event})
                elif kind == "text_start":
                    current_text_id = str(event.get("id") or text_id)
                    current_text_segment = ""
                    yield frame({"type": "text-start", "id": current_text_id})
                elif kind == "text_delta":
                    delta = str(event.get("delta", ""))
                    current_text_segment += delta
                    yield frame({
                        "type": "text-delta",
                        "id": str(event.get("id") or current_text_id),
                        "delta": delta,
                    })
                elif kind == "text_end":
                    last_text_segment = current_text_segment
                    yield frame({
                        "type": "text-end",
                        "id": str(event.get("id") or current_text_id),
                    })
                elif kind == "message":
                    final_text = str(event.get("text", ""))
                    if final_text and last_text_segment != final_text:
                        yield frame({"type": "text-start", "id": text_id})
                        yield frame({
                            "type": "text-delta",
                            "id": text_id,
                            "delta": final_text,
                        })
                        yield frame({"type": "text-end", "id": text_id})
                    yield frame({"type": "finish-step"})
                    yield frame({
                        "type": "data-conversation",
                        "data": {"conversation_id": conversation_id},
                    })
                elif kind == "error":
                    cancelled = event.get("code") == "run_cancelled"
                    failed = not cancelled
                    yield frame({"type": "data-agent-error", "data": event})
                    if not cancelled:
                        yield frame({
                            "type": "error",
                            "errorText": str(event.get("code", "agent_failed")),
                        })
                elif kind == "done":
                    yield frame({"type": "data-conversation", "data": event})
                    if cancelled:
                        yield frame({"type": "abort", "reason": "run_cancelled"})
                    else:
                        yield frame({
                            "type": "finish",
                            "finishReason": "error" if failed else "stop",
                        })
                    yield "data: [DONE]\n\n"
                    break
        finally:
            state.bus.unsubscribe(queue)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "x-vercel-ai-ui-message-stream": "v1",
        },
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


@router.get("/runs/{run_id}/approvals")
async def list_run_approvals(run_id: str, request: Request):
    state = _require_state(request)
    run = await state.read(lambda conn: conn.execute(
        "SELECT 1 FROM agent_run WHERE run_id=?", (run_id,)
    ).fetchone())
    if run is None:
        raise GeoLiteError("run_not_found", "Agent run was not found.", http_status=404)
    rows = await state.read(lambda conn: [
        dict(row) for row in conn.execute(
            "SELECT id,run_id,tool_name,summary,status,created_at,resolved_at "
            "FROM agent_approval WHERE run_id=? ORDER BY created_at",
            (run_id,),
        ).fetchall()
    ])
    return {"approvals": rows}


async def _resolve_approval(approval_id: str, decision: str, request: Request):
    state = _require_state(request)
    now = time.time()

    def resolve(conn):
        row = conn.execute(
            "SELECT * FROM agent_approval WHERE id=?", (approval_id,)
        ).fetchone()
        if row is None:
            raise GeoLiteError("approval_not_found", "Approval was not found.", http_status=404)
        if row["status"] != "pending":
            raise GeoLiteError(
                "approval_resolved", "Approval is no longer pending.", http_status=409
            )
        run = conn.execute(
            "SELECT status FROM agent_run WHERE run_id=?", (row["run_id"],)
        ).fetchone()
        if run is None or run["status"] not in ("pending", "running"):
            raise GeoLiteError(
                "run_not_active", "The Agent run is no longer active.", http_status=409
            )
        conn.execute(
            "UPDATE agent_approval SET status=?,resolved_at=? "
            "WHERE id=? AND status='pending'",
            (decision, now, approval_id),
        )
        return dict(conn.execute(
            "SELECT id,run_id,tool_name,summary,status,created_at,resolved_at "
            "FROM agent_approval WHERE id=?",
            (approval_id,),
        ).fetchone())

    return await state.write(resolve)


@router.post("/approvals/{approval_id}/approve")
async def approve_agent_operation(approval_id: str, request: Request):
    return await _resolve_approval(approval_id, "approved", request)


@router.post("/approvals/{approval_id}/reject")
async def reject_agent_operation(approval_id: str, request: Request):
    return await _resolve_approval(approval_id, "rejected", request)


@router.get("/runs/{run_id}/events")
async def replay_run_events(
    run_id: str,
    request: Request,
    after: int = Query(default=0, ge=0),
    limit: int = Query(default=500, ge=1, le=1000),
) -> StreamingResponse:
    state = _require_state(request)
    queue = state.bus.subscribe()
    run = await state.read(lambda conn: conn.execute(
        "SELECT status FROM agent_run WHERE run_id=?", (run_id,)
    ).fetchone())
    if run is None:
        state.bus.unsubscribe(queue)
        raise GeoLiteError("run_not_found", "Agent run was not found.", http_status=404)

    async def source() -> AsyncIterator[str]:
        last = after
        done_seen = False
        terminal = ("completed", "failed", "cancelled", "interrupted")
        try:
            # Subscribe before reading, drain all persisted pages, then consume
            # queued live events. Sequence checks discard overlap duplicates.
            while True:
                rows = await state.read(lambda conn, cursor=last: [
                    dict(row) for row in conn.execute(
                        "SELECT sequence,payload FROM agent_run_event "
                        "WHERE run_id=? AND sequence>? ORDER BY sequence LIMIT ?",
                        (run_id, cursor, limit),
                    ).fetchall()
                ])
                for row in rows:
                    sequence = int(row["sequence"])
                    if sequence <= last:
                        continue
                    last = sequence
                    payload = json.loads(row["payload"])
                    done_seen = done_seen or payload.get("type") == "done"
                    payload.update({"run_id": run_id, "sequence": sequence})
                    yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
                if len(rows) < limit:
                    break

            current = await state.read(lambda conn: conn.execute(
                "SELECT status FROM agent_run WHERE run_id=?", (run_id,)
            ).fetchone())
            if done_seen or current is None or current["status"] in terminal:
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
    existing = await state.read(lambda conn: conn.execute(
        "SELECT status,error_code FROM agent_run WHERE run_id=?", (run_id,)
    ).fetchone())
    if existing is None:
        raise GeoLiteError("run_not_found", "Agent run was not found.", http_status=404)
    terminal = ("completed", "failed", "cancelled", "interrupted")
    if existing["status"] in terminal:
        return {
            "run_id": run_id, "status": existing["status"],
            "error_code": existing["error_code"],
        }

    job = await state.jobs.cancel(run_id)
    if job is None:
        latest = await state.read(lambda conn: conn.execute(
            "SELECT status,error_code FROM agent_run WHERE run_id=?", (run_id,)
        ).fetchone())
        if latest is None:
            raise GeoLiteError("run_not_found", "Agent run was not found.", http_status=404)
        if latest["status"] in terminal:
            return {
                "run_id": run_id, "status": latest["status"],
                "error_code": latest["error_code"],
            }
        raise GeoLiteError(
            "run_not_cancellable", "The active run has no cancellable worker.",
            http_status=409,
        )

    child_job_ids = await state.read(lambda conn: [
        row["job_id"] for row in conn.execute(
            "SELECT job_id FROM background_job "
            "WHERE parent_run_id=? AND status IN ('pending','running')",
            (run_id,),
        ).fetchall()
    ])
    for child_job_id in child_job_ids:
        await state.jobs.cancel(child_job_id)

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
            {"type": "status", "stage": "cancelled"},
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
    latest = await state.read(lambda conn: conn.execute(
        "SELECT status,error_code FROM agent_run WHERE run_id=?", (run_id,)
    ).fetchone())
    return {
        "run_id": run_id,
        "status": latest["status"] if latest else job["status"],
        "error_code": latest["error_code"] if latest else job["error_code"],
    }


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
