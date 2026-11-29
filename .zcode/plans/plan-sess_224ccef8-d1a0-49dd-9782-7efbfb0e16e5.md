# GeoMindLite — integrated rebuild, spec-driven from day one

## Context

GeoMind (~/RS/Projects/GeoMind) is a hardened but heavy data-sovereign remote-sensing platform: 6 separately-versioned libs, 22 gateway routers, ~170-file memory engine, two frontends, 26 openspec specs. Its audit (plans/AUDIT-2026-11-22.md) fixed 100 findings and shows exactly what's essential vs bloat. GeoMindLite (~/RS/Projects/GeoMindLite, currently empty) is a leaner, faster, integrated rebuild.

**Owner decisions (confirmed):** agent-first — chat-with-map where the agent does the work, user-extensible agent tools (plugins/skills); training (geolearn) and METRIC ETa are OUT of v1; GeoDataEngine (~/RS/Projects/GeoDataEngine) consumed as submodule/subtree, **never edited**; everything free/local-first; ONNX text embedder included; single integrated Python package; one Studio-style frontend (English); OpenSpec SDD workflow.

## Best practices adopted from GeoMind (keep)

- Gateway-only API surface; libs never imported by the frontend.
- SQLite single-writer (one worker, asyncio write lock); WAL; FTS5 + sqlite-vec.
- SHA-256 content identity; provenance chain answer → citation → segment → asset_revision → objects/<sha>.
- Citations-or-abstention; [S#] keys enforced against retrieval hits; untrusted tool output wrapped in markers.
- Long ops = 202 {job_id} + GET /jobs/{id}; progress via SSE /api/v1/events; blocking facade calls in threadpool.
- Secrets only as env-var names (never persisted/returned); loopback bind + optional bearer token; COG conversion + overviews post-download; gateway tile proxy (browser never touches third parties).
- Studio frontend stack: React 19 + maplibre-gl + Tailwind 4 + vite-plugin-singlefile (6 runtime deps, no state lib needed).
- OpenSpec CLI workflow: proposal → spec deltas → design → tasks → apply → archive.

## Explicitly dropped (bloat)

- geolearn (24 modules), METRIC ETa physics (energy_balance/radiation/et/surface×12), qdrant+lance+numpy vector backends, voyage/cloudflare/openai embedding providers, llama.cpp embedders, vision embedders, eval subsystem, 12-command CLI, entities/farms/research-timelines, playbooks/plugins-as-arbitrary-python, second frontend (apps/web had fabricated-score integrity bugs), 26 process specs → thin capability specs.

## Target shape

```
GeoMindLite/
├── openspec/            # specs + changes (openspec init, real project context)
├── .agents/skills/      # copy GeoMind's 6 openspec skills (propose/apply/archive/explore/sync/update)
├── AGENTS.md            # invariants + commands for AI agents
├── pyproject.toml       # ONE package `geomindlite`, uv-managed, Python 3.12
├── vendor/GeoDataEngine # git submodule (path dep fallback if no remote)
├── src/geomindlite/
│   ├── config.py        # pydantic workspace settings
│   ├── storage/         # sqlite schema+migrations (atomic), object store (sha256)
│   ├── ingest/          # loaders: md/txt/code/pdf(pymupdf)/geojson/shapefile/geotiff + chunkers
│   ├── embeddings/      # onnx MiniLM (default, auto-download) + hashing fallback
│   ├── retrieval/       # FTS5 + vector RRF fusion, spatial/temporal filters
│   ├── qa/              # prompts, citation enforcement, abstention, LLM backends (openai-compat remote; free/local via base_url)
│   ├── agent/           # AgentCore loop (ported) + registry + DECLARATIVE plugin tools
│   ├── scenes/          # thin wrapper over GeoDataEngine fetch API (search/download/COG/tiles)
│   └── server/          # FastAPI app, ~12 routers: workspace, data, ingest, search, ask,
│                        # chat(SSE), feedback, jobs, events, providers, files, health
├── web/                 # Studio-style SPA: Acquire (map+ROI+scenes), Knowledge, Ask, Chat rail, Settings
└── tests/               # pytest (unit+integration, fake fetcher) + vitest
```

**Plugin/skill system (replaces GeoMind's exec-any-python):** tools live in `workspace/tools/*.yaml` — name, description, JSON-schema params, exec type (http | cli | module), path/output allowlists, optional hash pin. Registry loads+validates them at startup; agent discovers them like built-ins. Safe extensibility, no arbitrary code execution.

**Free stack:** Planetary Computer (keyless, free) for Landsat/S2; local ONNX embedder; LLM = any OpenAI-compatible endpoint (free tiers / LM Studio / llama.cpp server); files→markdown local (pymupdf; scanned-PDF lightweight VLM = future openspec change); basemaps proxied through gateway. Note: pymupdf is AGPL — acceptable for this local tool, flagged in AGENTS.md.

**GeoDataEngine seam:** wrap `data_engine.fetch` behind an adapter + integration tests with a FakeFetcher; its known regressions (2-corner UTM, coverage ratio, eager STAC client) are documented — fixes go upstream to that repo only, never in the subtree.

## Build order (each step = one OpenSpec change)

0. **Workspace setup (this session, before change 1):** `git init`, `uv init` + py3.12 pin, `openspec init`, copy skills from GeoMind `.agents/skills/`, write AGENTS.md + openspec/project.md context, `uv add` deps (fastapi, uvicorn, httpx, pydantic, rasterio, shapely, pypdf/pymupdf, onnxruntime, tokenizers, huggingface-hub, sqlite-vec, GeoDataEngine path dep), add GeoDataEngine submodule (check its `git remote -v`; path dep fallback).
1. **`bootstrap-workspace-storage`** — app shell (FastAPI, error envelope, jobs, SSE bus), sqlite storage, workspace settings, health. Gateway serves /api/v1.
2. **`add-document-ingest`** — loaders, chunkers, sha256 object store, embeddings, segment persistence, /ingest routes + job progress.
3. **`add-hybrid-search-qa`** — FTS5+vector fusion (RRF), /search, /ask with citation enforcement + abstention + llm backends.
4. **`add-scene-acquisition`** — ROI store, GeoDataEngine adapter (search/download with staged progress), COG conversion, tile+preview routes, /data routes.
5. **`add-agent-chat-tools`** — AgentCore port, built-in tools (memory search/ingest, scenes, ROI/map actions, sandboxed files), plugin manifests, /chat SSE + /tools routes.
6. **`add-studio-frontend`** — port GeoMind studio views (Acquire/Knowledge/Ask/Settings) + new Chat rail with tool cards driving the map; singlefile build; vitest.
7. **`harden-and-polish`** — port relevant audit fixes (auth token, 422 redaction, tile caching, settings persistence), benchmark protocol (citation resolution = 100%), README, docker-compose (optional).

Each change: proposal → specs → design → tasks via openspec skills; implementation only after artifacts complete; archive when done.

## Verification

- `uv sync && uv run pytest` per change; `uv run ruff check`; frontend `bun install && bun run check && bun test`.
- End-to-end (browser automation skill): run gateway (`uv run uvicorn geomindlite.server.app:app`) + `bun run dev` → 60-second demo: draw ROI → scene search → download with progress → ingest sample/ docs → ask → cited answer → plugin tool visible in agent chat.
- Citation resolution check: every citation resolves to a real segment with locator; abstention when no LLM configured (no crash).

## Notes

- Subagent quota was exhausted during planning — heavy exploration ran inline instead; implementation should prefer inline work or retry subagents later if needed.
- Machine facts: no pnpm (use bun), no conda (use uv; system py3.15 too new → pin 3.12), openspec CLI installed.