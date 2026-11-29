"""OpenAI-compatible chat backend (free remote tiers or local servers).

Key is read from the settings-named env var AT CALL TIME — never logged,
never persisted. Errors are redacted outward (S-011): stable
LLMUnavailable outward, raw detail in server logs only.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from typing import Any

import httpx

from geomindlite.config import WorkspaceSettings

log = logging.getLogger("geomindlite.qa")

_TIMEOUT_SECONDS = 30.0


class LLMUnavailable(RuntimeError):
    """The configured LLM could not be reached or refused the request."""


@dataclass
class LLMReply:
    text: str
    model: str


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: str  # raw JSON string from the model


@dataclass
class ToolChatReply:
    content: str
    tool_calls: list[ToolCall]


async def chat_with_tools(
    settings: WorkspaceSettings,
    messages: list[dict],
    tools: list[dict],
) -> ToolChatReply:
    """One chat completion with an OpenAI tools array (60s timeout).

    Models without tool support simply return content with no calls.
    """
    if not settings.llm_api_base_url:
        raise LLMUnavailable("No LLM endpoint configured.")
    api_key = os.environ.get(settings.llm_api_key_env, "").strip()
    url = settings.llm_api_base_url.rstrip("/") + "/chat/completions"
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
    payload: dict[str, Any] = {
        "model": settings.llm_model_id or "default",
        "temperature": 0.2,
        "messages": messages,
    }
    if tools:
        payload["tools"] = [
            {"type": "function", "function": tool} for tool in tools
        ]
    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(url, json=payload, headers=headers)
    except httpx.HTTPError as exc:
        log.warning("LLM request failed: %r", exc)
        raise LLMUnavailable("LLM endpoint unreachable.") from exc
    if response.status_code >= 400:
        log.warning("LLM returned %s: %s", response.status_code, response.text[:300])
        raise LLMUnavailable(f"LLM returned HTTP {response.status_code}.")
    try:
        body = response.json()
        choice = body["choices"][0]["message"]
        calls = [
            ToolCall(
                id=str(c.get("id", "")),
                name=str(c["function"]["name"]),
                arguments=str(c["function"].get("arguments", "{}")),
            )
            for c in choice.get("tool_calls") or []
        ]
        return ToolChatReply(content=choice.get("content") or "", tool_calls=calls)
    except (KeyError, IndexError, ValueError, TypeError) as exc:
        log.warning("LLM response shape unexpected: %.200s", response.text)
        raise LLMUnavailable("Malformed LLM response.") from exc


def llm_configured(settings: WorkspaceSettings) -> bool:
    """True when a base URL is set and the named env var holds a key."""
    if not settings.llm_api_base_url:
        return False
    return bool(os.environ.get(settings.llm_api_key_env, "").strip())


async def chat(
    settings: WorkspaceSettings,
    system: str,
    user: str,
) -> LLMReply:
    """One-shot chat completion (no tools, temperature 0.2)."""
    if not settings.llm_api_base_url:
        raise LLMUnavailable("No LLM endpoint configured.")
    api_key = os.environ.get(settings.llm_api_key_env, "").strip()
    url = settings.llm_api_base_url.rstrip("/") + "/chat/completions"
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
    payload = {
        "model": settings.llm_model_id or "default",
        "temperature": 0.2,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    }
    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT_SECONDS) as client:
            response = await client.post(url, json=payload, headers=headers)
    except httpx.HTTPError as exc:
        log.warning("LLM request failed: %r", exc)
        raise LLMUnavailable("LLM endpoint unreachable.") from exc
    if response.status_code >= 400:
        log.warning(
            "LLM returned %s: %s", response.status_code, response.text[:300]
        )
        raise LLMUnavailable(f"LLM returned HTTP {response.status_code}.")
    try:
        body = response.json()
        text = body["choices"][0]["message"]["content"] or ""
    except (KeyError, IndexError, ValueError) as exc:
        log.warning("LLM response shape unexpected: %.200s", response.text)
        raise LLMUnavailable("Malformed LLM response.") from exc
    return LLMReply(text=text.strip(), model=str(body.get("model", "")))
