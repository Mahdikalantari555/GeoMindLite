# Tasks: redesign-geoai-workspace-ux

> Implementation checklist. Do not check a task until its code is implemented and its stated verification has run.

## 0. Baseline and protocol discovery
- [ ] 0.1 Reconcile the OpenSpec change with the installed OpenSpec CLI and run `openspec validate redesign-geoai-workspace-ux`.
- [x] 0.2 Inspect current React shell, ChatRail, API client, Agent SSE route/core, EventBus, JobRegistry, SQLite migrations and existing acquisition/knowledge/skills views.
- [ ] 0.3 In a local checkout, capture backend/frontend baseline test, lint, type-check and build results before code changes.
- [ ] 0.4 Inspect all JobRegistry submit call sites and define migration/retention compatibility against the current workspace fixture.

## 1. Durable Agent runs and jobs
- [ ] 1.1 Add append-only SQLite migration for durable Agent run metadata and ordered run events; define indexes, retention and foreign keys.
- [ ] 1.2 Persist job records and terminal results/references through the existing single-writer storage facade.
- [ ] 1.3 Refactor Agent execution ownership so HTTP client disconnect does not cancel the run.
- [ ] 1.4 Add run list/detail/cancel and event replay endpoints with workspace-scoped validation and bounded pagination.
- [ ] 1.5 Add monotonically increasing event sequence IDs; persist before broadcast and replay before switching to live events.
- [ ] 1.6 Reconcile pending/running jobs and runs at startup; mark non-resumable work interrupted with stable codes.
- [ ] 1.7 Propagate cancellation to Agent tasks and cancellable child jobs; ensure terminal state is persisted exactly once.
- [ ] 1.8 Add tests for persistence, event ordering, reconnect, client disconnect, restart reconciliation, cancellation, retention and redaction.

## 2. Vercel AI SDK streaming adapter
- [ ] 2.1 Select mutually compatible stable `ai` and `@ai-sdk/react` versions; install with Bun and commit generated `web/bun.lock`.
- [ ] 2.2 Implement FastAPI adapter from Python Agent events to the documented AI SDK UI message stream protocol.
- [ ] 2.3 Keep Python Agent orchestration, tool registry, GIS operations and approval enforcement unchanged in ownership.
- [ ] 2.4 Migrate ChatRail to SDK message/status/stop handling and typed activity data parts.
- [ ] 2.5 Add stream adapter/client tests for text, data parts, tool lifecycle, provider errors, abort and reconnect.

## 3. Activity Timeline and restoration
- [ ] 3.1 Define typed run and tool activity models shared by API and frontend.
- [ ] 3.2 Render a collapsible per-assistant-message Timeline with stable tool item IDs, status, elapsed duration and actual progress.
- [ ] 3.3 Add run discovery and restore active/history states after page refresh or conversation switch.
- [ ] 3.4 Add Stop UI wired to backend cancellation; never display fabricated ETA or hidden chain-of-thought.
- [ ] 3.5 Preserve rendering of historical conversations and legacy SSE event records.

## 4. Workspace and GIS UX
- [ ] 4.1 Refactor App shell into resizable/collapsible Workspace, Map and Agent surfaces with responsive drawer/tab behavior.
- [ ] 4.2 Add a Layer Manager with visibility, order, opacity, rename, remove, zoom-to and metadata/source inspection supported by current APIs.
- [ ] 4.3 Add persistent raster/vector style editing using existing style contracts; expose only backend-supported controls.
- [ ] 4.4 Improve Acquisition workflow with clear AOI/sensor/date/filter controls, result preview and effective-parameter review.
- [ ] 4.5 Preserve document ingest/search/Q&A as a Knowledge/Library workflow, separate from teaching.

## 5. Teach Agent
- [ ] 5.1 Design typed Memory proposal/approval and CRUD contracts; distinguish contextual Memory from executable Skills.
- [ ] 5.2 Add Teach Agent panel with approved Memory review/edit/disable/delete and provenance.
- [ ] 5.3 Improve Skills authoring with guided visual/natural-language steps; keep the validated declarative DSL and advanced JSON editor optional.
- [ ] 5.4 Add chat-to-teaching proposal flow with explicit user approval; never auto-save inferred memories or skills.

## 6. Verification and delivery
- [ ] 6.1 Run `uv run pytest` and `uv run ruff check src tests`.
- [ ] 6.2 Run `bun run check`, `bun run test` and `bun run build`.
- [ ] 6.3 Add deterministic Playwright coverage for responsive layout, teaching approval, stream timeline, refresh/replay and cancellation.
- [ ] 6.4 Review migrations, API compatibility, security/redaction, resource bounds and complete diff.
- [ ] 6.5 Update README/status docs only for behavior actually implemented and verified.
