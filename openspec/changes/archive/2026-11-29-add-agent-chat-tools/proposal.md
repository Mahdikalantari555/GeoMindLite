# Proposal — add-agent-chat-tools

## Why

The owner's stated core: **chat with the map where the agent does the work**,
and the agent can **gain tools like plugins/skills**. GeoMind's AgentCore
loop (budgets, untrusted-output wrapping, [S#] citations) is ported; its
exec-any-python plugin hole (audit S-021) is replaced by declarative,
integrity-checked tool manifests.

## What Changes

- Migration 0005: `conversation` and `turn` tables (chat history).
- `agent/core.py`: budgeted plan→tool-call loop over an OpenAI-compatible
  tool-calling endpoint; emits SSE events (`status`, `tool_call`,
  `tool_result`, `message`, `error`, `done`) per turn; tool results wrapped
  in `<untrusted_tool_output>` markers; history persisted.
- Built-in tools: `memory_search`, `memory_ingest`, `answer` (full /ask
  flow), `roi_create`, `scene_search`, `scene_download` (returns job id),
  `map_focus` (emits a UI-action event), `file_read` (workspace-sandboxed).
- Declarative plugin tools: `workspace/tools/*.yaml` — name, description,
  JSON-schema params, exec type:
  - `http`: templated URL (GET), JSON response, response truncated;
  - `cli`: argv-template with an absolute, allowlisted executable, no shell;
  - `module`: python file under `workspace/plugins/` imported ONLY when the
    manifest's sha256 hash matches (integrity gate; no hash ⇒ rejected).
  Invalid manifests are skipped with warnings, never crash the gateway.
- Routes: `POST /agent/chat` (SSE), `GET /agent/conversations`,
  `GET /agent/conversations/{id}`, `GET /agent/tools`,
  `POST /agent/tools/reload`.

## Capabilities

### New Capabilities

- `agent-chat`: SSE chat loop with tool calling, budgets, persistence.
- `agent-plugins`: declarative tool manifests with integrity-gated module
  loading.

### Modified Capabilities

(none)

## Impact

- Code: `src/geomindlite/agent/`, router `agent.py`, migration 0005,
  `qa/llm.py` gains tool-calling chat.
- Dependencies: none added.

## Non-goals

- Token-level streaming (per-iteration messages instead), agent
  multi-file planners, MCP transport, UI-side plugin editor.
