from __future__ import annotations

import json

import pytest

from geomindlite.config import WorkspaceSettings
from geomindlite.qa import llm


pytestmark = pytest.mark.asyncio


class FakeStreamResponse:
    status_code = 200
    headers = {"content-type": "text/event-stream"}

    def __init__(self, lines: list[str]):
        self.lines = lines

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def aiter_lines(self):
        for line in self.lines:
            yield line

    async def aread(self):
        return b""


class FakeClient:
    def __init__(self, response):
        self.response = response

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    def stream(self, method, url, **kwargs):
        assert method == "POST"
        assert kwargs["json"]["stream"] is True
        return self.response


async def test_chat_with_tools_streams_text_and_reassembles_tool_calls(monkeypatch):
    lines = [
        "data: " + json.dumps({"choices": [{"delta": {"content": "Hello "}}]}),
        "data: " + json.dumps({"choices": [{"delta": {"content": "world"}}]}),
        "data: " + json.dumps({"choices": [{"delta": {"tool_calls": [
            {"index": 0, "id": "call-1", "function": {
                "name": "roi_create", "arguments": "{\"name\":"
            }},
        ]}}]}),
        "data: " + json.dumps({"choices": [{"delta": {"tool_calls": [
            {"index": 0, "function": {"arguments": "\"Field\"}"}},
        ]}}]}),
        "data: [DONE]",
    ]
    response = FakeStreamResponse(lines)
    monkeypatch.setattr(llm.httpx, "AsyncClient", lambda **kwargs: FakeClient(response))
    chunks = []

    async def on_delta(value: str):
        chunks.append(value)

    reply = await llm.chat_with_tools_stream(
        WorkspaceSettings(llm_api_base_url="https://llm.example/v1"),
        [{"role": "user", "content": "create an ROI"}],
        [],
        on_delta=on_delta,
    )

    assert reply.content == "Hello world"
    assert chunks == ["Hello world"]
    assert len(reply.tool_calls) == 1
    assert reply.tool_calls[0].id == "call-1"
    assert reply.tool_calls[0].name == "roi_create"
    assert json.loads(reply.tool_calls[0].arguments) == {"name": "Field"}


async def test_chat_with_tools_falls_back_when_provider_ignores_stream(monkeypatch):
    body = {
        "choices": [{
            "message": {"content": "Fallback answer.", "tool_calls": []}
        }]
    }

    class JsonResponse(FakeStreamResponse):
        headers = {"content-type": "application/json"}

        async def aread(self):
            return json.dumps(body).encode()

    response = JsonResponse([])
    monkeypatch.setattr(llm.httpx, "AsyncClient", lambda **kwargs: FakeClient(response))
    chunks = []

    async def on_delta(value: str):
        chunks.append(value)

    reply = await llm.chat_with_tools_stream(
        WorkspaceSettings(llm_api_base_url="https://llm.example/v1"),
        [{"role": "user", "content": "hello"}],
        [],
        on_delta=on_delta,
    )

    assert reply.content == "Fallback answer."
    assert chunks == ["Fallback answer."]
