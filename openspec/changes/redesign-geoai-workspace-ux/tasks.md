# Tasks: redesign-geoai-workspace-ux

> Implementation checklist. Check only work that is implemented and verified. CI evidence: [run 48964958020](https://github.com/Mahdikalantari555/GeoMindLite/actions/runs/48964958020).

## 0. Baseline and protocol discovery
- [x] 0.1 Run `openspec validate redesign-geoai-workspace-ux --strict` in CI. **PASS:** run [48966565331](https://github.com/Mahdikalantari555/GeoMindLite/actions/runs/48966565331).
- [x] 0.2 Inspect React shell, ChatRail, API client, Agent SSE/core, EventBus, JobRegistry, SQLite migrations and existing acquisition/knowledge/skills views.
- [x] 0.3 Capture pre-change baseline against the exact PR base SHA in CI. **PASS:** base SHA regression run [48966368053](https://github.com/Mahdikalantari555/GeoMindLite/actions/runs/48966368053): Ruff + 107 Python tests; TypeScript + 11 Vitest tests + production build.
- [x] 0.4 Inspect JobRegistry submit call sites and define migration/retention compatibility against workspace fixtures.

## 1. Durable Agent runs and jobs
- [x] 1.1 Add SQLite migrations for durable jobs, Agent runs/events, approved Memory, parent-child job linkage and operation approvals.
- [x] 1.2 Persist job records and bounded terminal results through the single-writer storage facade.
- [x] 1.3 Keep Agent execution alive after HTTP client disconnect; shield run submission and persist/replay events.
- [x] 1.4 Add run list/detail/cancel and event replay endpoints with workspace-scoped validation and bounded pagination.
- [x] 1.5 Add monotonic event sequences; persist before broadcast and replay before switching to live events.
- [x] 1.6 Reconcile pending/running jobs and runs at startup; mark interrupted work and expire pending operation approvals with stable codes.
- [x] 1.7 Propagate cancellation to Agent tasks and linked child jobs; use cooperative cancellation checks in blockwise raster workers and guard terminal transitions.
- [x] 1.8 Cover persistence, event replay/pagination, client disconnect, restart reconciliation, cancellation, retention, redaction and child-job cancellation. **PASS:** 137 Python tests; run [48966565331](https://github.com/Mahdikalantari555/GeoMindLite/actions/runs/48966565331).

## 2. Vercel AI SDK streaming adapter
- [x] 2.1 Pin compatible `ai` / `@ai-sdk/react` dependencies and commit the Bun lockfile.
- [x] 2.2 Implement FastAPI-to-Vercel-AI-SDK UI message/data-part adapter.
- [x] 2.3 Keep Python Agent orchestration, tool registry and GIS execution authoritative.
- [x] 2.4 Migrate ChatRail to SDK messages/status/stop handling and typed activity data.
- [x] 2.5 Cover text/data/tool/approval events, client disconnect, replay and cancellation. **PASS:** backend and browser suites.
- [x] 2.6 Stream public provider text deltas through the Vercel AI SDK adapter; assemble streamed tool-call fragments, ignore private reasoning fields, fall back for providers without SSE support, and redact provider errors. Backend stream/fallback/error tests and UI adapter tests pass.

## 3. Activity Timeline and restoration
- [x] 3.1 Define typed run, job, Memory, approval and frontend activity models.
- [x] 3.2 Render collapsible per-assistant-message Timeline with tool states, elapsed duration and actual backend progress.
- [x] 3.3 Discover active runs and restore event history after refresh/conversation changes.
- [x] 3.4 Wire Stop to backend cancellation, including linked child jobs; do not fabricate ETA or expose hidden reasoning.
- [x] 3.5 Preserve historical conversation rendering and legacy SSE event compatibility.

## 4. Project and GIS UX
- [x] 4.1 Rename the user-facing workspace panel to Project while retaining internal storage/API compatibility.
- [x] 4.2 Initialize a persistent Default Project automatically on first launch; manual project creation is not required for normal use.
- [x] 4.3 Allow optional additional Project creation and activation without deleting the previous Project; reject attempts to overwrite the currently active Project.
- [x] 4.4 Add responsive Project/Map/Agent surfaces with resizable/collapsible panels and persisted layout preferences.
- [x] 4.5 Add Layer Manager visibility/order, rename, remove, zoom-to, metadata and persistent raster opacity/palette/stretch controls.
- [x] 4.6 Expose the existing RGB raster renderer with validated distinct source-band assignment; vector symbology remains unsupported by the raster-only layer model.
- [x] 4.7 Add selectable AOI, sensor/date/filter controls, result preview and effective-query review. Cloud-cover filtering is explicitly client-side.
- [x] 4.8 Keep document ingest/search/Q&A in Knowledge/Library, separate from Teach Agent.

## 5. Teach Agent
- [x] 5.1 Add typed Memory proposal/approval and CRUD contracts, distinct from executable Skills.
- [x] 5.2 Add Teach panel for approved Memory review/edit/disable/delete and provenance.
- [x] 5.3 Add visual/natural-language Skill authoring, server validation, explicit approve-and-save, constrained DSL and optional JSON editor.
- [x] 5.4 Add chat-to-teaching proposal flow; Memory requires explicit approval and Skill drafts are not saved/executed automatically.

## 6. Verification and delivery
- [x] 6.1 Run Python tests and Ruff in CI. **PASS:** 137 tests; lint passed, run [48966565331](https://github.com/Mahdikalantari555/GeoMindLite/actions/runs/48966565331).
- [x] 6.2 Run TypeScript, Vitest and production build in CI. **PASS:** 11 Vitest tests; typecheck/build passed, run [48966565331](https://github.com/Mahdikalantari555/GeoMindLite/actions/runs/48966565331).
- [x] 6.3 Add deterministic Playwright coverage for responsive layout, acquisition AOI, Skills validation/approval, Memory/operation approvals and Agent timeline/progress. **PASS:** 11 browser tests (10 mocked-gateway + 1 real FastAPI / mock-LLM scenario), run [48966565331](https://github.com/Mahdikalantari555/GeoMindLite/actions/runs/48966565331).
- [x] 6.4 Add Playwright refresh/replay and Stop/cancellation scenarios; verify real FastAPI provider streaming and persisted event replay with a deterministic mock LLM.
- [x] 6.5 Review the full PR diff for security, cancellation races, persistence/replay, compatibility and UI regressions. No blocking issue found in the reviewed scope.
- [ ] 6.6 Run a separately labelled live MPC archive and user-local-data smoke test. **USER-OWNED:** the user will run this on their own machine with their real data; remote CI uses isolated deterministic fixtures only.
