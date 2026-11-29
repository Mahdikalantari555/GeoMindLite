# Tasks — add-agent-chat-tools

## 1. Migration + LLM tool calling

- [ ] 1.1 Migration 0005: `conversation`, `turn` tables.
- [ ] 1.2 `qa/llm.py`: `chat_with_tools` (OpenAI-compat tools array,
      tool_calls parsing, 60s timeout, typed errors).

## 2. Tool registry

- [ ] 2.1 `agent/tools.py`: ToolSpec + built-ins — memory_search ([S#]
      keys), memory_ingest, answer, roi_create, scene_search,
      scene_download, map_focus, file_read (sandboxed,
      path_outside_workspace).
- [ ] 2.2 Unit tests: sandbox escape rejection; roi_create emits map
      action; memory_search keys consistent per turn.

## 3. Plugin manifests

- [ ] 3.1 `agent/plugins.py`: manifest validation (pydantic), http/cli/
      module executors, sha256 integrity gate, skip-with-warning on invalid.
- [ ] 3.2 Tests: http plugin via templated GET (local ASGI app), cli plugin
      (absolute executable), module plugin with matching hash loads,
      missing/mismatched hash rejected without import, bad manifest skipped.

## 4. Agent loop + routes

- [ ] 4.1 `agent/core.py`: budgeted loop, SSE event emission, untrusted
      wrapping, history window, persistence of turns.
- [ ] 4.2 Router `agent.py`: POST /agent/chat (SSE), conversations list/
      detail (404), GET /agent/tools, POST /agent/tools/reload.
- [ ] 4.3 Integration tests: full turn with fake tool-calling LLM (memory
      search → cited final message); tool_call/tool_result/map_action/done
      events present; history persisted; budget exhaustion graceful;
      tools listing shows builtin+plugin; reload works.

## 5. Verification

- [ ] 5.1 pytest green; ruff clean; README updated.
