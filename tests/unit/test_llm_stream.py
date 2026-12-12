from __future__ import annotations

import json
from types import SimpleNamespace

import httpx
import pytest

from geomindlite.qa import llm


def _settings():
    return SimpleNamespace(
        llm_api_base_url="https://llm.example/v1",
        llm_api_key_env="GEOMIND_TEST_LLM_KEY",
        llm_model_id="test-model",
    )


def _install_transport(monkeypatch, handler):
    transport = httpx.MockTransport(handler)
    real_client = httpx.AsyncClient

    def client_factory(*, timeout):
        return real_client(transport=transport, timeout=timeout)

    monkeypatch.setattr(llm.httpx, "AsyncClient", client_factory)


@pytest.mark.asyncio
async def test_streamed_chat_assembles_tool_calls_and_only_emits_public_content(
    monkeypatch,
):
    monkeypatch.delenv("GEOMIND_TEST_LLM_KEY", raising=False)
    chunks = [
        {"choices": [{"delta": {"content": "Answer "}}]},
        {"choices": [{"delta": {"content": "streamed."}}]},
        {"choices": [{"delta": {"reasoning_content": "private reasoning"}}]},
        {"choices": [{"delta": {"tool_calls": [
            {
                "index": 0,
                "id": "call-1",
                "function": {"name": "layer_", "arguments": '{"layer_id":'},
            }
        ]}}]},
        {"choices": [{"delta": {"tool_calls": [
            {
                "index": 0,
                "function": {"name": "statistics", "arguments": '"red-1"}'},
            }
        ]}}]},
    ]
    body = "".join(f"data: {json.dumps(chunk)}\n\n" for chunk in chunks)
    body += "data: [DONE]\n\n"

    def handler(request):
        payload = json.loads(request.content)
        assert payload["stream"] is True
        return httpx.Response(
            200,
            headers={"content-type": "text/event-stream"},
            content=body,
        )

    _install_transport(monkeypatch, handler)
    deltas: list[str] = []

    async def on_delta(value: str) -> None:
        deltas.append(value)

    reply = await llm.chat_with_tools_stream(
        _settings(),
        [{"role": "user", "content": "Run a layer query."}],
        [{"name": "layer_statistics"}],
        on_delta,
    )

    assert reply.content == "Answer streamed."
    assert "".join(deltas) == reply.content
    assert "private reasoning" not in reply.content
    assert len(reply.tool_calls) == 1
    assert reply.tool_calls[0].id == "call-1"
    assert reply.tool_calls[0].name == "layer_statistics"
    assert json.loads(reply.tool_calls[0].arguments) == {"layer_id": "red-1"}


@pytest.mark.asyncio
async def test_streaming_falls_back_when_provider_rejects_stream_parameter(monkeypatch):
    monkeypatch.delenv("GEOMIND_TEST_LLM_KEY", raising=False)
    payloads = []

    def handler(request):
        payload = json.loads(request.content)
        payloads.append(payload)
        if payload.get("stream"):
            return httpx.Response(
                400,
                json={"error": {"message": "stream is not supported"}},
            )
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "Fallback answer"}}]},
        )

    _install_transport(monkeypatch, handler)
    deltas: list[str] = []

    async def on_delta(value: str) -> None:
        deltas.append(value)

    reply = await llm.chat_with_tools_stream(
        _settings(),
        [{"role": "user", "content": "Hello."}],
        [],
        on_delta,
    )

    assert reply.content == "Fallback answer"
    assert deltas == ["Fallback answer"]
    assert [payload.get("stream", False) for payload in payloads] == [True, False]


@pytest.mark.asyncio
async def test_provider_stream_errors_are_redacted(monkeypatch):
    monkeypatch.delenv("GEOMIND_TEST_LLM_KEY", raising=False)

    def handler(request):
        return httpx.Response(
            503,
            json={"error": {"message": "provider-secret-internal-detail"}},
        )

    _install_transport(monkeypatch, handler)
    deltas: list[str] = []

    async def on_delta(value: str) -> None:
        deltas.append(value)

    with pytest.raises(llm.LLMUnavailable) as error:
        await llm.chat_with_tools_stream(
            _settings(),
            [{"role": "user", "content": "Hello."}],
            [],
            on_delta,
        )

    assert "provider-secret-internal-detail" not in str(error.value)
    assert deltas == []
