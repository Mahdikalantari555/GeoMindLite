"""Search + ask + answer routes (hybrid-retrieval / cited-qa specs)."""

from __future__ import annotations

from functools import partial
from typing import Any

from anyio import to_thread
from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field

from geomindlite.errors import GeoLiteError
from geomindlite.qa.service import ask as ask_service
from geomindlite.qa.store import get_answer
from geomindlite.retrieval.search import hybrid_search
from geomindlite.server.state import AppState

router = APIRouter(tags=["search"])


class SearchBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1)
    k: int = Field(default=8, ge=1, le=50)


class AskBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1)
    top_n: int = Field(default=6, ge=1, le=20)


def _require_state(request: Request) -> AppState:
    state: AppState = request.app.state.core
    if state.workspace is None:
        raise GeoLiteError(
            "workspace_not_configured", "Create a workspace first.",
            http_status=409,
        )
    return state


@router.post("/search")
async def search(body: SearchBody, request: Request) -> dict[str, Any]:
    state = _require_state(request)
    workspace = state.workspace
    assert workspace is not None
    embedder = None
    if workspace.db.vector_ready:
        embedder = state.embedder_for(workspace.settings)
    hits = await to_thread.run_sync(
        partial(
            hybrid_search, workspace, body.query, k=body.k, embedder=embedder
        )
    )
    return {
        "query": body.query,
        "hits": [
            {
                "segment_id": h.segment_id,
                "text": h.text,
                "relevance": round(h.relevance, 4),
                "score": round(h.score, 6),
                "dense_score": h.dense_score,
                "sparse_score": h.sparse_score,
                "rank": h.rank,
                **h.provenance(),
            }
            for h in hits
        ],
    }


@router.post("/ask")
async def ask(body: AskBody, request: Request) -> dict[str, Any]:
    state = _require_state(request)
    workspace = state.workspace
    assert workspace is not None
    embedder = None
    if workspace.db.vector_ready:
        embedder = state.embedder_for(workspace.settings)
    result = await ask_service(
        workspace,
        workspace.settings,
        body.question,
        top_n=body.top_n,
        embedder=embedder,
    )
    return {
        "answer_id": result.answer_id,
        "question": result.question,
        "text": result.text,
        "abstained": result.abstained,
        "abstention_reason": result.abstention_reason,
        "citations": result.citations,
        "evidence": result.evidence,
    }


@router.get("/answers/{answer_id}")
async def answer(answer_id: str, request: Request) -> dict[str, Any]:
    state = _require_state(request)
    return await state.read(lambda conn: get_answer(conn, answer_id))
