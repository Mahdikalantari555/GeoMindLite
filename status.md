# GeoMindLite — Status

**Updated:** 2026-12-11 · **Branch:** main · **Mode:** shipped-core freeze (no new features, polish backlog open)

GeoMindLite is a lean, free, local-first rebuild of GeoMind: a chat-with-map remote-sensing agent in **one Python package** + **one React frontend**. It consumes GeoDataEngine as a read-only git submodule (never edited), ingests local documents with citations-or-abstention QA, and is built spec-first with OpenSpec.

## Shipped (5 archived OpenSpec changes)

| Change | What |
|---|---|
| `bootstrap-workspace-storage` | FastAPI gateway shell, error envelope, SSE bus, jobs (202 → poll), SQLite single-writer (WAL, FTS5 + sqlite-vec), workspace/settings, health |
| `add-document-ingest` | Loaders (md/txt/code/pdf/shapefile/geojson/geotiff), chunkers, SHA-256 object store, ONNX text embedder (Xenova/all-MiniLM-L6-v2) + hashing fallback |
| `add-hybrid-search-qa` | FTS5 + vector hybrid search (RRF), `/ask` with citation enforcement `[S#]` and explicit abstention, OpenAI-compatible LLM backends |
| `add-scene-acquisition` | ROI store, GeoDataEngine adapter (6 sensors: landsat, sentinel-2, sentinel-1, sentinel-1-rtc, hls-l30, hls-s30), idempotent download jobs, COG/overviews, XYZ tile rendering with disk cache |
| `add-agent-chat-tools` | Budgeted agent loop, built-in tools (memory search/ingest, scenes, ROI/map actions), declarative YAML plugin tools (`workspace/tools/*.yaml`), SSE chat with untrusted-output wrapping |

Plus `add-studio-frontend` code (React 19 + MapLibre GL + Tailwind 4, singlefile build) — implemented and building, **archive pending**.

## Tests

- **97 pytest tests pass** (unit + integration, offline with FakeAdapter/FakeFetcher)
- **4 vitest** (SSE parser) pass; `bun run check` (tsc) clean
- Live smoke (Planetary Computer): real scene search + download job succeeded end-to-end

## In-flight / known gaps

- **Tiler:** geographic tile math rewritten (`src/geomindlite/scenes/tiler.py`); needs one live re-verification that PNG tiles render non-empty (previous build served empty 270 B tiles). `add-studio-frontend` change archives after that check.
- **Next change — `harden-and-polish`:** port audit fixes (auth token enforcement, 422 input-stripping, tile cache headers, settings persistence), benchmark protocol (citation resolution = 100%), README expansion, optional docker-compose.
- Basemap proxy to OpenTopoMap is network-blocked on the dev machine (expected; not a code defect).

## Run it

```bash
uv sync
uv run uvicorn geomindlite.server.app:app --port 8000   # gateway (single worker)

cd web && bun install && bun run dev                     # :5174 → proxies /api → :8000
bun run build                                            # single-file production build
```

```bash
uv run pytest                                            # 97 tests
uv run ruff check src tests
```

## Architecture invariants (see `AGENTS.md`)

1. Frontend consumes only `/api/v1` — browser never contacts third parties.
2. SQLite single writer (one uvicorn worker, WAL, writes behind asyncio lock).
3. **Citations or abstention** — never fabricate; provenance chain answer → citation → segment → asset revision → object.
4. Content identity = SHA-256.
5. Long ops are jobs (202 + SSE progress).
6. Blocking calls in threadpool.
7. Secrets only as env-var names (`GEOMINDLITE_LLM_API_KEY`), never persisted/returned.
8. `vendor/GeoDataEngine` is read-only; undeclared upstream deps are declared in our `pyproject.toml`.

## Spec workflow

Every change: `openspec-propose` → specs → design → tasks → validate → `openspec-apply-change` → `openspec-archive-change`. Archived changes live in `openspec/changes/archive/`.
