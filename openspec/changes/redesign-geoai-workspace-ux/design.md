# Design: redesign-geoai-workspace-ux

## 1. Current implementation findings

Inspected on `main` at `37640f871644c8eba446c0b3f9b0010d63941d86`.

- `web/src/App.tsx` renders a narrow icon/text navigation, a fixed 320px view panel, MapLibre canvas and fixed ChatRail. Panels are not resizable/collapsible.
- `web/src/components/ChatRail.tsx` stores messages in component state, renders tool calls/results as separate text rows, and restores only user/assistant turns from conversation history.
- `web/src/lib/api.ts` implements a custom POST + SSE parser for `/api/v1/agent/chat`; no Vercel AI SDK dependency is present in `web/package.json`.
- `src/geomindlite/server/routers/agent.py` streams events from `run_chat`. The generator cancels the runner when its consumer disconnects, so an in-flight agent turn is not durable.
- `conversation` and `turn` are already persisted in SQLite (migration 5); conversation history persistence should be extended, not replaced.
- `src/geomindlite/server/jobs.py` keeps jobs in an in-memory `OrderedDict`; `GET /jobs/{id}` cannot recover them after process restart. The SSE EventBus is broadcast-only, bounded and non-replayable.
- `KnowledgeView.tsx` combines file ingestion, asset listing, hybrid search and document Q&A. It is not a teaching or memory-management workflow.
- `AcquireView.tsx` already sends ROI, sensor and date range to the API, but has a rudimentary form and no first-class preview/parameter summary.
- `SkillsView.tsx` exposes a JSON editor to ordinary users. Preserve the constrained DSL and validation, but make common authoring and editing visual/natural-language first.

## 2. Product experience

### Workspace composition

Use a three-surface desktop workspace:
1. **Workspace panel**: Data, Layers, Analysis, Teach Agent and Settings.
2. **Map workspace**: persistent MapLibre canvas, map controls, selection and contextual layer overlays.
3. **GeoAI Agent**: conversation, run status and per-message Activity Timeline.

All three surfaces are resizable/collapsible with sensible persisted layout defaults. On narrow screens, use mutually exclusive drawers/tabs; do not compress all three columns into unusable widths. Preserve the current single React application and shared store.

### Teach Agent

- Teach through natural language in the Agent chat.
- The Agent proposes a concise interpretation and a typed candidate; it never silently saves a new memory or skill.
- A dedicated Teach Agent panel manages two distinct resources:
  - **Memory**: approved facts, domain rules and preferences that inform future reasoning; editable, disableable and deletable.
  - **Skills**: versioned, constrained workflows that perform allowlisted operations; inspect, edit, validate, approve, run and review history.
- A memory is contextual knowledge, not executable code or model fine-tuning. A Skill is a deterministic declarative workflow, not a memory.
- Keep the existing document ingest/search/Q&A functionality available as a separate Knowledge/Library tool, not conflated with teaching.

### Acquisition and layers

Acquisition is a guided workflow: AOI → sensor/product → date range → cloud/quality filters supported by the backend → preview results → explicit download selection → durable job progress → registered layers. Do not display controls unsupported by the source adapter. Keep parameter values visible before execution and preserve current ROI/date/sensor API contracts unless an explicit extension is implemented.

Layer Manager must expose visibility, order, opacity, rename, remove, zoom-to, metadata/source/CRS and supported style controls. Raster styling includes band or RGB assignment, stretch and color ramp where supported. Vector styling includes fill/outline/line width and attribute classification where supported. Style edits must persist through the existing layer style API and must not mutate source pixels.

Analysis remains a first-class tool surface. Agent and direct forms invoke the same deterministic gateway APIs; outputs become selectable, inspectable map layers/results with provenance.

## 3. Agent streaming architecture

### Decision: Vercel AI SDK UI + FastAPI adapter

Use the Vercel AI SDK React UI package (`useChat`) for message state, streaming lifecycle, cancellation UI and tool/data parts. Keep all orchestration, LLM calls, GIS tools, approvals and persistence in Python/FastAPI. Do not add the AI SDK server-side agent runtime or move tools to TypeScript.

Implement a server-side adapter that maps the existing Python agent event model to the AI SDK UI message stream protocol. Pin compatible `ai` / `@ai-sdk/react` versions together and update the Bun lockfile with the package manager; do not hand-edit lock metadata.

### Event contract

Every run has a stable `run_id`, conversation ID, created/updated timestamps, status and monotonically increasing event sequence. The stream exposes typed, safe UI events:
- `run.started`
- `agent.status` (interpreting, planning, awaiting_approval, executing, synthesizing)
- `tool.started`, `tool.progress`, `tool.completed`, `tool.failed`, `tool.skipped`
- `approval.required`, `approval.resolved`
- `run.completed`, `run.failed`, `run.cancelled`

The adapter may encode these as SDK data parts and map assistant text to text parts. Keep stable IDs for mutable progress parts. Never stream private chain-of-thought, raw exceptions, credentials, full sensitive tool arguments or untrusted tool output as executable instructions. Show concise plan summaries and safe tool input summaries only.

### Timeline and status

Each assistant response owns a collapsible Activity Timeline. Tool events are grouped under that run in sequence order, with safe summaries, actual progress, duration and stable error codes. Show elapsed time from persisted timestamps. Show ETA only when a measurable workload and reliable progress rate exist; otherwise show elapsed time and current stage only. The Stop action must request backend cancellation and show the actual terminal state.

## 4. Durable runs and jobs

Conversation/turn history remains in the existing schema. Add append-only migrations for durable agent runs, ordered run events and durable background jobs (or an equivalent normalized model after inspecting current storage constraints).

Required semantics:
- Create and persist the run before returning the streaming response.
- The agent runner must be owned by the application/job manager, not the HTTP response generator. Client disconnect must not cancel execution.
- Persist each state transition and activity event before publishing it to subscribers.
- Reconnect by `run_id` and last acknowledged event sequence; replay missing events, then continue live streaming without gaps.
- Provide list/detail/cancel endpoints with workspace-scoped authorization and bounded pagination.
- Persist result references and stable error codes, not unbounded result blobs or raw exception text.
- On startup, reconcile non-terminal jobs/runs. Mark non-resumable interrupted work as `interrupted`/failed with a stable code; only resume operations explicitly designed to be idempotent and recoverable. Never report a running job that no longer has a worker.
- Retain bounded history with an explicit retention policy; do not silently evict active or unacknowledged runs.
- Keep SQLite single-writer discipline and move blocking database work off the event loop.

## 5. Migration and compatibility

- Append migrations only; never edit historical migrations.
- Preserve existing `/agent/conversations`, `/agent/chat`, `/jobs/{id}` and scene/analysis routes during a compatibility window.
- Keep the existing custom SSE client behavior covered until the SDK adapter is verified; remove legacy parsing only after all supported flows use the new contract.
- Existing conversation records remain readable. Older turns without activity metadata render normally with an empty timeline.
- Keep all browser networking on the same-origin FastAPI gateway.

## 6. Testing strategy

- Backend unit/integration: run creation, event ordering, event replay, reconnect without duplicate/lost events, cancellation, client disconnect, restart reconciliation, retention and redaction.
- Frontend: SDK stream protocol fixtures, text/data part rendering, tool timeline grouping, elapsed time, stop state, restore after refresh and mobile panel navigation.
- End-to-end: use a deterministic fake LLM and synthetic workspace; verify a complete tool run, browser refresh during execution, replay and final result.
- Run `uv run pytest`, `uv run ruff check src tests`, `bun run check`, `bun run test` and `bun run build`.
- Live provider/MPC tests remain separately labelled and are not required for deterministic CI.

## 7. Open implementation constraints

- Verify the current OpenSpec CLI schema/validation in a local checkout before claiming the change validates; this environment cannot resolve GitHub for a local clone.
- Inspect the complete job submission call sites before changing JobRegistry constructor/submit semantics.
- Confirm SDK protocol/version against the selected package release and update `web/bun.lock` using Bun.
- Do not mark any implementation task complete until its code and required checks are executed.
