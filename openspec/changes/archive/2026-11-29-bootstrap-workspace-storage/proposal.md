# Proposal — bootstrap-workspace-storage

## Why

GeoMindLite has no runtime yet: the repo holds scaffold + specs only. Every
later capability (ingest, QA, scenes, agent) needs the same foundation — a
single-writer SQLite workspace, a SHA-256 object store, governed settings,
and a gateway shell with jobs/SSE/error conventions. Building these once,
spec-first, prevents re-importing GeoMind's heavier alternatives.

## What Changes

- New package skeleton `src/geomindlite/` with the module seams
  (`storage/`, `server/`) the remaining changes fill in.
- Workspace lifecycle: `POST /api/v1/workspace` (init), `GET` (status),
  `PUT /api/v1/workspace/settings` — one active workspace rooted at a
  directory holding SQLite DB + `objects/` + `workspace.yaml`.
- SQLite storage layer: WAL, foreign keys, **atomic** migrations (versioned,
  no `executescript` implicit-commit bug — GeoMind audit M-050), FTS5 and
  sqlite-vec extensions loaded, schema limited to what this change owns
  (`workspace_meta`, `settings`, plus migration framework).
- Content-addressed object store: write-once `objects/<sha256>`, streamed
  hashing, dedupe by identity.
- Settings with **secret indirection**: `llm_api_key_env` names an env var;
  runtime `llm_api_key` sets `os.environ` in-process only — never persisted,
  never returned (GeoMind S-007/S-008/S-012 discipline, key-env allowlist).
- Gateway shell: FastAPI app at `/api/v1`, error envelope
  `{error:{code,message,detail?}}` (422s must not echo `input` — S-009),
  request-id middleware, CORS from env, loopback-first uvicorn entrypoint,
  optional bearer token.
- Job system: `202 {job_id}` → `GET /jobs/{id}`, bounded registry with
  terminal-eviction (G-030), synchronized progress updates (G-029), SSE
  broadcast at `/api/v1/events` publishing only id/status/progress (S-010).
- Blocking facade calls dispatched via `anyio.to_thread` (invariant 6).

## Capabilities

### New Capabilities

- `workspace-storage`: workspace lifecycle, SQLite single-writer storage with
  atomic migrations, object store, settings + secret handling.
- `gateway-core`: HTTP app conventions — error envelope, health, background
  jobs, SSE event bus, security defaults (loopback, token, CORS, redaction).

### Modified Capabilities

(none — first capability-building change; `openspec/specs/` is empty)

## Impact

- Code: creates `src/geomindlite/{config,storage,server}` and app entrypoint;
  no other modules exist yet.
- API: adds `/health`, `/api/v1/workspace*`, `/api/v1/jobs/{id}`,
  `/api/v1/events`.
- Dependencies: none added (fastapi/uvicorn/pydantic already present).

## Non-goals

- No ingest, retrieval, QA, scenes, or agent endpoints (later changes).
- No multi-workspace sessions; no auth beyond optional static bearer token.
- No frontend changes (web/ does not exist yet).
