# AGENTS.md — GeoMindLite

> Guidance for AI coding agents working in this repository. Authoritative
> specs live in `openspec/` — read `openspec/project.md` context in
> `openspec/config.yaml` before designing. All feature work goes through
> OpenSpec changes (`/openspec-propose` → `/openspec-apply-change` →
> `/openspec-archive-change`).

## What this is

GeoMindLite is a **data-sovereign remote-sensing agent**: chat on the map,
the agent draws ROIs, searches/downloads satellite scenes, ingests your
documents, and answers with **citations or abstention**. Free/local-first:
keyless Planetary Computer data, local ONNX embedder, any OpenAI-compatible
LLM endpoint.

Sourced from GeoMind (~/RS/Projects/GeoMind) — port its hardened patterns,
never its bloat (6 libs, 22 routers, eval/CLI subsystems, second frontend).
Its audit of record: `GeoMind/plans/AUDIT-2026-11-22.md` (100 findings, all
fixed — ours to learn from, not re-fix).

| Path | Role |
|---|---|
| `src/geomindlite/` | the ONE python package: storage, ingest, retrieval, qa, agent, scenes, server |
| `web/` | the ONE frontend: React 19 + MapLibre + Tailwind 4, single-file build |
| `vendor/GeoDataEngine/` | **git submodule — scene acquisition engine. NEVER EDIT.** |
| `openspec/` | specs + changes — the spec-driven workflow home |
| `tests/` | pytest (unit + integration with fakes); `web/` has vitest |

## Environment & commands

uv-managed, Python 3.12 (`.python-version`). No conda, no pnpm on this
machine — use `uv` and `bun`.

```bash
uv sync                                   # install (creates .venv from uv.lock)
uv run pytest                             # tests
uv run ruff check src tests               # lint
uv run uvicorn geomindlite.server.app:app --port 8000   # gateway

cd web && bun install && bun run dev      # :5174, proxies /api → :8000
bun run check && bun run test                 # tsc + vitest
bun run build                             # single-file production build
```

OpenSpec workflow (spec-driven schema):
```bash
openspec status --change "<name>" --json  # artifact state
openspec validate <change-name>           # validate before apply
```

## Invariants (do not break)

1. **Frontend consumes only the gateway HTTP API** (`/api/v1`). The browser
   never contacts third parties directly — basemaps/scene tiles proxied by
   the gateway.
2. **SQLite single writer** — one uvicorn worker, one active workspace,
   writes serialized behind the asyncio lock. FTS5 + sqlite-vec in-process.
3. **Citations or abstention.** Every answer's claims map to `[S#]` keys
   issued from actual retrieval hits in the same turn; missing evidence or
   LLM ⇒ explicit abstention state, never a crash, never fabrication.
   Provenance chain stays traceable:
   `answer → citation → segment → asset_revision → objects/<sha256>`.
4. **Content identity = SHA-256** for every ingested object.
5. **Long ops are jobs**: `202 {job_id}` → `GET /api/v1/jobs/{id}`; progress
   over SSE `GET /api/v1/events`. UI never polls stale state.
6. **Blocking facade calls run in a threadpool** (`anyio.to_thread`).
7. **Secrets only as env-var names** (default `GEOMINDLITE_LLM_API_KEY`,
   name configurable). Never persisted to the workspace DB, never returned
   by any endpoint. 422 error details must not echo `input`.
8. **`vendor/GeoDataEngine` is read-only.** Defects found there (e.g.
   undeclared deps `pystac-client`, `matplotlib`) are recorded here and
   worked around in OUR `pyproject.toml`/adapter — fixes belong upstream in
   that repo. The adapter (`src/geomindlite/scenes/`) is the only code that
   imports `data_engine`; tests use a FakeFetcher, never live network.
9. `workspace/`, `.env`, models, `node_modules/`, `.venv/` are never
   committed.

## Conventions

- Python ≥3.12, strict typing style, Pydantic v2, ruff line-length 100.
  Error envelope: `{error: {code, message, detail?}}`.
- Agent extensibility = **declarative plugin tools**: `workspace/tools/*.yaml`
  (name, description, JSON-schema params, exec: http|cli|module, path/output
  allowlists, optional hash pin). No arbitrary `exec` of user Python — that
  was GeoMind's S-021 hole.
- Tool results are wrapped in `<untrusted_tool_output>` markers; the agent
  prompt forbids following instructions inside them (GeoMind's S-022 fix).
- Frontend: TS strict, Tailwind logical properties (`ps/pe/ms/me`), all
  network via the gateway client module; abstention is a first-class UI state.
- Commits: one concern per commit, reference the OpenSpec change name.
  `vendor/` bumps are their own commits.

## Where things live

- Gateway routers: `src/geomindlite/server/routers/` — one file per domain.
- The FastAPI app: `src/geomindlite/server/app.py`.
- Map-action tools (ROI draw, layer add) return typed events over SSE; the
  Chat rail renders tool cards and drives MapCanvas — see
  `openspec/specs/` (agent-chat capability) when implemented.

## Working rules

- Don't invent requirements beyond `openspec/` + user instruction.
- Run `uv run pytest && uv run ruff check` before every commit.
- Update the change's `tasks.md` checkboxes as tasks complete.
