# Design — add-agent-chat-tools

## Context

GeoMind sources: `geoagent/agent.py` (AgentCore loop, ported), `registry.py`
(570 lines — replaced by a flat dict registry), `plugins.py` (exec-any-py —
replaced by manifest+hash system per S-021), `tools/memory_tools.py`
(pattern for untrusted wrapping). Chat UI contract arrives in change 6;
this change defines the SSE protocol it consumes.

## Goals / Non-Goals

**Goals:** the agent can search/download scenes, ingest, answer with
citations, move the map, and gain tools safely.
**Non-Goals:** token streaming, MCP, remote plugin registry (proposal).

## Decisions

1. **Loop** (`agent/core.py`): port AgentCore shape — budgets (8 iters /
   25 calls / wall clock), per-turn [S#] key tracking for memory_search,
   OpenAI `tools` array from the registry, `tool_calls` accumulation.
   Non-streaming per iteration; events emitted per stage.
2. **LLM tool calling** (`qa/llm.py`): `chat_with_tools(settings, messages,
   tools)` → {content, tool_calls:[{id,name,arguments}]}. Timeout 60s
   (multi-tool turns). Parse failures → `LLMUnavailable` (typed error).
3. **Registry**: dict name → `ToolSpec(name, description, parameters,
   fn, kind: builtin|plugin)`. Built-ins close over AppState via a context
   object (workspace, emit map_action). No orchestrator/playbook layers.
4. **Plugin loader** (`agent/plugins.py`): yaml.safe_load each manifest,
   validate with pydantic; http: only `https://` URLs except localhost
   (free local integrations), URL-quote substituted params; cli: argv
   assembly via shlex-free template split, absolute executable check,
   subprocess run with timeout 30s, cwd=workspace; module: importlib
   spec_from_file_location ONLY after sha256 verification. Each module file
   must register `TOOL = {"name":…, "description":…, "params":…,
   "function": callable}` at import.
5. **Map actions**: built-in `map_focus(bounds)` and roi_create emit
   `map_action` SSE events `{action: "focus", bounds:[…]}]` /
   `{action: "add_roi", id, geometry}` — the frontend listens (change 6).
6. **Persistence**: migration 0005 `conversation`, `turn(id,
   conversation_id, role, content, tool_calls JSON, created_at)`. History
   window: last 20 turns sent to the model (trimmed for budget).
7. **SSE**: reuse gateway-core event pattern — a per-request generator
   (async queue) driven by the loop; POST body {conversation_id?, message}.
   conversation_id created when absent and returned in the `done` event.

## Risks / Trade-offs

- [Non-streaming iterations feel slower] → acceptable v1; tokens later.
- [Local models with weak tool-calling] → loop degrades gracefully to
  plain answers (no tool_calls = final text).
- [URL-templated plugins could hit intranet] → https-or-localhost rule +
  single-user local product; documented.

## Migration Plan

Migration 0005 appended. No data migration.

## Open Questions

None.
