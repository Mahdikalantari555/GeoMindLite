"""Ask service: retrieve → abstention gates → LLM → citation enforcement
→ persistence. Machine-enforced citations-or-abstention (cited-qa spec)."""

from __future__ import annotations

import logging
import re
import sqlite3
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from functools import partial
from typing import Any

from anyio import to_thread

from geomindlite.config import WorkspaceSettings
from geomindlite.qa import llm as llm_module
from geomindlite.qa.llm import LLMUnavailable
from geomindlite.qa.prompts import SYSTEM_PROMPT, build_user_prompt
from geomindlite.retrieval.fusion import SearchHit
from geomindlite.retrieval.search import hybrid_search
from geomindlite.workspace import Workspace

log = logging.getLogger("geomindlite.qa")

_CITE_RE = re.compile(r"\[S(\d+)\]")
_AbstainReason = str

ChatFn = Callable[[WorkspaceSettings, str, str], Awaitable[Any]]


@dataclass
class AskResult:
    answer_id: str
    question: str
    text: str
    abstained: bool
    abstention_reason: _AbstainReason | None
    citations: list[dict[str, Any]] = field(default_factory=list)
    evidence: list[dict[str, Any]] = field(default_factory=list)


def extract_citation_keys(text: str) -> list[int]:
    return [int(m) for m in _CITE_RE.findall(text)]


def map_citations(
    answer_id: str,
    answer_text: str,
    sources: list[SearchHit],
) -> list[dict[str, Any]]:
    """[Sn] → evidence hit n-1. Out-of-range keys dropped (machine gate)."""
    citations: list[dict[str, Any]] = []
    seen: set[int] = set()
    for key in extract_citation_keys(answer_text):
        index = key - 1
        if not 0 <= index < len(sources) or key in seen:
            continue
        seen.add(key)
        hit = sources[index]
        citations.append(
            {
                "answer_id": answer_id,
                "segment_id": hit.segment_id,
                "locator": hit.locator,
                "source_rank": index,
            }
        )
    return citations


async def ask(
    workspace: Workspace,
    settings: WorkspaceSettings,
    question: str,
    *,
    top_n: int = 6,
    embedder=None,
    chat_fn: ChatFn | None = None,
) -> AskResult:
    """Full ask flow. ``chat_fn`` overrides the LLM call (tests)."""
    chat_call: ChatFn = chat_fn or llm_module.chat

    hits = await to_thread.run_sync(
        partial(
            hybrid_search, workspace, question, k=top_n, embedder=embedder
        )
    )
    evidence = [hit.provenance() for hit in hits]

    if not hits:
        return await _persist_abstain(
            workspace, question, evidence, "no_evidence"
        )
    if not llm_module.llm_configured(settings) and chat_fn is None:
        return await _persist_abstain(
            workspace, question, evidence, "llm_unconfigured"
        )

    prompt = build_user_prompt(question, hits)
    try:
        reply = await chat_call(settings, SYSTEM_PROMPT, prompt)
    except LLMUnavailable:
        log.warning("ask: LLM unavailable", exc_info=True)
        return await _persist_abstain(
            workspace, question, evidence, "llm_unavailable"
        )

    # Model-level abstention phrasing
    if reply.text.splitlines()[:1] == ["ABSTAIN"]:
        return await _persist_abstain(
            workspace, question, evidence, "insufficient_evidence",
            text=reply.text,
        )

    answer_id = uuid.uuid4().hex[:16]
    citations = map_citations(answer_id, reply.text, hits)
    if not citations:
        # zero valid citations ⇒ ungrounded answer (machine gate)
        return await _persist_abstain(
            workspace, question, evidence, "citation_required",
            text=reply.text,
        )

    def persist(conn: sqlite3.Connection) -> None:
        conn.execute(
            "INSERT INTO answer (id, question, text, abstained, abstention_reason, evidence)"
            " VALUES (?, ?, ?, 0, NULL, ?)",
            (
                answer_id,
                question,
                reply.text,
                _evidence_json(evidence),
            ),
        )
        for citation in citations:
            conn.execute(
                "INSERT INTO citation (id, answer_id, segment_id, locator, source_rank)"
                " VALUES (?, ?, ?, ?, ?)",
                (
                    uuid.uuid4().hex[:16],
                    citation["answer_id"],
                    citation["segment_id"],
                    _json(citation["locator"]),
                    citation["source_rank"],
                ),
            )

    await to_thread.run_sync(partial(workspace.db.write, persist))
    return AskResult(
        answer_id=answer_id,
        question=question,
        text=reply.text,
        abstained=False,
        abstention_reason=None,
        citations=citations,
        evidence=evidence,
    )


async def _persist_abstain(
    workspace: Workspace,
    question: str,
    evidence: list[dict[str, Any]],
    reason: str,
    *,
    text: str = "",
) -> AskResult:
    answer_id = uuid.uuid4().hex[:16]

    def persist(conn: sqlite3.Connection) -> None:
        conn.execute(
            "INSERT INTO answer (id, question, text, abstained, abstention_reason, evidence)"
            " VALUES (?, ?, ?, 1, ?, ?)",
            (answer_id, question, text, reason, _evidence_json(evidence)),
        )

    await to_thread.run_sync(partial(workspace.db.write, persist))
    return AskResult(
        answer_id=answer_id,
        question=question,
        text=text,
        abstained=True,
        abstention_reason=reason,
        citations=[],
        evidence=evidence,
    )


def _json(value: Any) -> str:
    import json

    return json.dumps(value, ensure_ascii=False)


def _evidence_json(evidence: list[dict[str, Any]]) -> str:
    import json

    return json.dumps(
        [
            {
                "segment_id": e["segment_id"],
                "title": e["title"],
                "locator": e["locator"],
            }
            for e in evidence
        ],
        ensure_ascii=False,
    )
