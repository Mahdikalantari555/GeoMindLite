# Tasks — bootstrap-workspace-storage

## 1. Package skeleton + config

- [x] 1.1 Create `src/geomindlite/__init__.py` (version, public re-exports)
      and `py.typed`.
- [x] 1.2 `src/geomindlite/config.py`: `WorkspaceSettings` (Pydantic v2,
      `extra="forbid"`): workspace path, `llm_provider` (`api` default),
      `llm_model_id`, `llm_api_base_url`, `llm_api_key_env` (default
      `GEOMINDLITE_LLM_API_KEY`, regex-validated), `embedding_provider`
      (`onnx` default) / `embedding_model` (`Xenova/all-MiniLM-L6-v2`),
      `offline: bool`. Secret field `llm_api_key` excluded from
      serialization; a `SettingsPublic` whitelist model for responses.
- [x] 1.3 Settings persistence: load/save `workspace.yaml` (0600) in the
      workspace dir; unknown keys rejected on load.

## 2. Storage layer (workspace-storage spec)

- [x] 2.1 `storage/database.py`: connection factory (WAL, foreign_keys ON,
      busy_timeout, FTS5 assert, sqlite-vec load → `vector_ready` flag);
      `read(fn)` / `write(fn)` sync helpers; migration runner applying
      `(version, statements)` lists one transaction each with
      `geomindlite_meta` bookkeeping; idempotent re-open; failure rolls back
      and raises `StorageUnavailable`.
- [x] 2.2 `storage/migrations.py`: migration 0001 — `geomindlite_meta`,
      `settings` tables (documented as the only tables this change owns).
- [x] 2.3 `storage/objects.py`: `put_bytes`/`put_file` (sha256, write-once,
      `objects/<aa>/<rest…>`), `open_object`, `verify_object`; unit tests
      for dedupe, round-trip, corruption detection.
- [x] 2.4 `workspace.py`: `create_workspace(dir, overwrite_ok)` /
      `open_workspace(dir)` returning `Workspace` (paths, db, settings);
      refuses non-empty dir without overwrite (`workspace_exists`).
- [x] 2.5 Unit tests: migration atomicity (inject failing stmt → version
      unchanged, no partial tables), re-open idempotence, degraded vector
      flag, single-writer serialization (two threads), reader-during-writer.

## 3. Errors + security (gateway-core spec)

- [x] 3.1 `server/errors.py`: `GeoLiteError(code, message, status)`;
      handlers → envelope; validation handler strips `input`/`ctx`; 500
      handler logs traceback + returns correlation id.
- [x] 3.2 `server/auth.py`: optional bearer dependency
      (`GEOMINDLITE_API_TOKEN`, `compare_digest`), health exempt.

## 4. Jobs + events (gateway-core spec)

- [x] 4.1 `server/jobs.py`: `JobRegistry` (bounded 1000, oldest-terminal
      eviction, thread-safe progress mutation), `submit(coro_fn)` → 202
      record; terminal states `succeeded|failed|cancelled`; error stored as
      stable code + correlation id (detail logged only).
- [x] 4.2 `server/events.py`: SSE bus — per-subscriber `asyncio.Queue`
      (bounded, drop-oldest), heartbeat task, publish from jobs on
      id/status/progress/error_code only; subscriber disconnect isolation.

## 5. App assembly

- [x] 5.1 `server/state.py`: `AppState` — workspace handle, write lock
      (`asyncio.Lock`), registries; `call_storage(fn)` = lock + to_thread;
      lifespan wires workspace open/migrations.
- [x] 5.2 `server/app.py`: FastAPI app — request-id middleware, CORS
      (`GEOMINDLITE_CORS_ORIGINS`, dev defaults), `/health` (version,
      workspace ready, search readiness), routers: workspace, jobs, events.
- [x] 5.3 `server/routers/workspace.py`: POST create (202-free, sync small),
      GET status, PUT settings (secret indirection per spec); response
      whitelist model.
- [x] 5.4 `server/routers/jobs.py` + `server/routers/events.py`: GET job,
      GET SSE stream.
- [x] 5.5 `server/main.py`: `python -m geomindlite.server` runner, loopback
      default host, single worker note.

## 6. Verification

- [x] 6.1 Integration tests (httpx ASGI): fresh init → status ready;
      double-create without overwrite → `workspace_exists` envelope; 422
      body has no submitted values; token enforcement on/off; job 202 →
      poll → SSE received only id/status/progress; registry eviction keeps
      running jobs; health before workspace → ok:true ready:false.
- [x] 6.2 `uv run pytest` green; `uv run ruff check src tests` clean.
- [x] 6.3 Manual: `uv run uvicorn ...` boots on 127.0.0.1:8000, `/health`
      JSON correct, README status table updated.
