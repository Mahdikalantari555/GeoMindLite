# Design — bootstrap-workspace-storage

## Context

Repo has scaffold only (`pyproject.toml`, uv env py3.12, GeoDataEngine
submodule, openspec). GeoMind's equivalents live at
`GeoMind/server/src/geofront_api/{state,jobs,events,errors,auth}.py` and
`GeoMind/libs/geomemory/src/geomemory/storage/` — we port their *hardened
behavior*, not their structure (facade/repo pattern, 9 repositories, config
duplication are dropped for one flat module per concern).

## Goals / Non-Goals

**Goals:**
- Storage + gateway seams exactly wide enough for changes 2–5 to plug in
  without touching these contracts again.
- All GeoMind audit classes M-050..M-053, G-029..G-031, S-007..S-013 fixed
  by construction.

**Non-Goals:**
- No document/segment tables (change 2), no ROI/scene tables (change 4),
  no agent tables (change 5) — migrations for those belong to their changes.
- No auth roles, no HTTPS, no rate limiting.

## Decisions

1. **Flat modules, not repositories pattern.** `storage/database.py` (engine,
   lock, migration runner), `storage/objects.py` (store), `config.py`
   (settings models). GeoMind's 9-repo layer + facade duplicated logic and
   drifted from SearchService (its own audit note); a single write path
   behind `database.write()` closure API keeps the lock invariant mechanical.
   *Alternative considered:* keep repos for testability — rejected: modules
   with narrow public functions are equally testable without the indirection.
2. **Migrations = list of `(version, [stmts])`, applied in one transaction
   each** with explicit `BEGIN IMMEDIATE` via sqlite3 autocommit control;
   version row in the same transaction (fixes M-050 where `executescript`
   implicitly committed). `PRAGMA user_version` is NOT used as the version
   record (not transactional in old SQLite builds); a `geomindlite_meta`
   table is.
3. **Write lock = single `asyncio.Lock` held in app state**; sync storage
   functions are plain functions run via `anyio.to_thread`; the async
   facade (`server/state.py`) wraps `lock + to_thread` so routes cannot
   forget either (GeoMind G-028 pattern). Background job workers get the
   same helper.
4. **sqlite-vec loaded per connection** in the connection factory; load
   failure flips a `vector_ready` flag instead of crashing (spec's degraded
   mode). FTS5 presence asserted at open (it ships in CPython's SQLite).
5. **Object store**: `<objects>/<sha[:2]>/<sha[2:]>` write-once with
   `os.link` fallback to copy; verification helper hashes-on-read for the
   corruption scenario (used by tests + maintenance, not on hot path).
6. **Jobs**: in-process registry dict + monotonic id; bound 1000 with
   oldest-terminal eviction (G-030); `asyncio.Event`-free — SSE bus gets a
   `asyncio.Queue` per subscriber with slow-consumer drop + heartbeat task
   (S-010: events carry only id/status/progress/error_code). Progress
   mutation via a small dataclass updated under the same event-loop lock
   the registry uses (G-029).
7. **Secrets**: settings model has `llm_api_key: str|None = None` marked
   exclude-from-serialization + `llm_api_key_env` with regex
   `^GEOMINDLITE_[A-Z0-9_]+$` (S-008 pattern, our prefix). Response models
   re-serialize through a whitelist model — belt and suspenders vs
   `exclude=True` alone (S-007).
8. **Errors**: exception `GeoLiteError(code, message, http_status)` +
   handlers for it, RequestValidationError (strip `input`/`ctx` from
   details — S-009), StarletteHTTPException, and fallback 500 with
   correlation id (uuid4 short) logged with traceback.
9. **Auth**: `GEOMINDLITE_API_TOKEN` optional; FastAPI dependency on
   `/api/v1` router (health exempt) comparing with `secrets.compare_digest`.
   Binding is the uvicorn entrypoint's job (`--host` default 127.0.0.1 in
   `server/main.py` runner) — the app object itself stays host-agnostic.

## Risks / Trade-offs

- [sqlite-vec wheel availability on unusual platforms] → degraded mode is
  spec'd; ingest/retrieval changes must respect `vector_ready`.
- [In-process job registry lost on restart] → accepted for v1 (GeoMind
  same); running jobs are re-derivable, terminal results for finished
  downloads live in the DB by change 4.
- [Single asyncio.Lock serializes all writes] → v1 write volume is ingest +
  downloads; WAL keeps readers unblocked. Revisit only if profiling says so.
- [matplotlib pulled by GeoDataEngine `__init__`] → import cost paid at
  first `data_engine` import in change 4, not at gateway boot; scenes
  adapter imports lazily.

## Migration Plan

Not applicable (greenfield). Rollback = `git revert`; workspace dirs are
user data, never touched by code removal.

## Open Questions

None blocking. Embedding dimension pinning (384, MiniLM) is deferred to
change 2's migration, which is free to add tables.
