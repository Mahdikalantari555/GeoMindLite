"""Cited QA: enforcement, abstention modes, persistence resolvability."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass

import pytest

from geomindlite.config import WorkspaceSettings
from geomindlite.embeddings import HashingProvider
from geomindlite.ingest.pipeline import ingest_file
from geomindlite.qa import service as qa_service
from geomindlite.qa.service import ask
from geomindlite.workspace import create_workspace

pytestmark = pytest.mark.asyncio


@dataclass
class FakeReply:
    text: str
    model: str = "fake"


@pytest.fixture
def workspace(tmp_path):
    ws = create_workspace(tmp_path / "ws")
    doc = tmp_path / "note.md"
    doc.write_text(
        "# Field Note\n\nThe reservoir level dropped to seventy percent "
        "after the June heatwave."
    )
    ingest_file(ws, doc, HashingProvider())
    return ws


def _fake_llm(text: str):
    async def chat_fn(settings, system, user):
        return FakeReply(text=text)

    return chat_fn


async def test_grounded_answer_persists_citations(workspace) -> None:
    settings = WorkspaceSettings()
    result = await ask(
        workspace,
        settings,
        "What is the reservoir level?",
        embedder=HashingProvider(),
        chat_fn=_fake_llm(
            "The reservoir dropped to [S1] seventy percent after the June heatwave [S1]."
        ),
    )
    assert not result.abstained
    assert result.citations
    assert result.citations[0]["segment_id"]


async def test_ungrounded_answer_abstains(workspace) -> None:
    result = await ask(
        workspace,
        WorkspaceSettings(),
        "What is the reservoir level?",
        embedder=HashingProvider(),
        chat_fn=_fake_llm("It is definitely fine, no citations needed."),
    )
    assert result.abstained
    assert result.abstention_reason == "citation_required"


async def test_fabricated_keys_dropped(workspace) -> None:
    result = await ask(
        workspace,
        WorkspaceSettings(),
        "What is the reservoir level?",
        embedder=HashingProvider(),
        chat_fn=_fake_llm("Level [S9] is high [S1]."),
    )
    assert not result.abstained
    assert [c["source_rank"] for c in result.citations] == [0]


async def test_no_evidence_abstains(tmp_path) -> None:
    empty = create_workspace(tmp_path / "empty")
    result = await ask(
        empty,
        WorkspaceSettings(),
        "anything at all",
        embedder=HashingProvider(),
        chat_fn=_fake_llm("whatever"),
    )
    assert result.abstained
    assert result.abstention_reason == "no_evidence"


async def test_nonsense_query_still_gated(workspace) -> None:
    # dense KNN always returns neighbors; the citation gate still applies
    result = await ask(
        workspace,
        WorkspaceSettings(),
        "zzzqqq nothing matches this",
        embedder=HashingProvider(),
        chat_fn=_fake_llm("No idea, no citations."),
    )
    assert result.abstained
    assert result.abstention_reason == "citation_required"


async def test_no_llm_abstains_with_evidence(workspace) -> None:
    result = await ask(
        workspace,
        WorkspaceSettings(),  # no base URL configured
        "reservoir level",
        embedder=HashingProvider(),
    )
    assert result.abstained
    assert result.abstention_reason == "llm_unconfigured"
    assert result.evidence  # evidence still returned


async def test_llm_failure_abstains(workspace) -> None:
    from geomindlite.qa.llm import LLMUnavailable

    async def failing(settings, system, user):
        raise LLMUnavailable("down")

    result = await ask(
        workspace,
        WorkspaceSettings(),
        "reservoir level",
        embedder=HashingProvider(),
        chat_fn=failing,
    )
    assert result.abstained
    assert result.abstention_reason == "llm_unavailable"


async def test_ask_route_and_answer_resolution(app, client, tmp_path):
    from geomindlite.ingest.pipeline import ingest_file

    workspace = create_workspace(tmp_path / "ws")
    workspace.settings.embedding_provider = "hashing"  # keep tests offline
    doc = tmp_path / "d.md"
    doc.write_text("# Note\n\nReservoir volume fell to seventy percent.")
    ingest_file(workspace, doc, HashingProvider())
    app.state.core.workspace = workspace

    resp = await client.post("/api/v1/ask", json={"question": "reservoir?"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["abstained"] is True
    assert body["abstention_reason"] == "llm_unconfigured"

    detail = await client.get(f"/api/v1/answers/{body['answer_id']}")
    assert detail.status_code == 200
    assert detail.json()["abstained"] is True

    missing = await client.get("/api/v1/answers/none")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "answer_not_found"


async def test_ask_route_grounded_with_injected_llm(app, client, tmp_path):
    from geomindlite.ingest.pipeline import ingest_file

    workspace = create_workspace(tmp_path / "ws")
    workspace.settings.embedding_provider = "hashing"  # keep tests offline
    workspace.settings.llm_api_base_url = "http://fake-llm"
    doc = tmp_path / "d.md"
    doc.write_text("# Note\n\nReservoir volume fell to seventy percent.")
    ingest_file(workspace, doc, HashingProvider())
    app.state.core.workspace = workspace
    import os

    os.environ["GEOMINDLITE_LLM_API_KEY"] = "test-key"

    async def fake_chat(settings, system, user):
        return FakeReply(text="Volume fell to seventy percent [S1].")

    original = qa_service.llm_module.chat
    qa_service.llm_module.chat = fake_chat
    try:
        resp = await client.post("/api/v1/ask", json={"question": "reservoir?"})
    finally:
        qa_service.llm_module.chat = original

    assert resp.status_code == 200
    body = resp.json()
    assert body["abstained"] is False
    assert body["citations"]

    # machine invariant: every citation resolves to a real segment w/ locator
    detail = await client.get(f"/api/v1/answers/{body['answer_id']}")
    answer = detail.json()
    assert answer["citations"]
    for citation in answer["citations"]:
        assert citation["resolves"]
        assert "page" in citation["locator"] or citation["locator"]


async def test_concurrent_asks_serialize(workspace):
    settings = WorkspaceSettings()

    async def run():
        return await ask(
            workspace,
            settings,
            "reservoir level",
            embedder=HashingProvider(),
        )

    results = await asyncio.gather(*(run() for _ in range(5)))
    assert all(r.abstained for r in results)
    assert all(r.abstention_reason == "llm_unconfigured" for r in results)
