# GeoMindLite Development and Verification Guide

## 1. Repository setup

GeoMindLite uses Python 3.12 with uv and the React frontend uses Bun. The GeoDataEngine source is a git submodule at vendor/GeoDataEngine; it is a read-only dependency.

    git clone --recurse-submodules https://github.com/Mahdikalantari555/GeoMindLite.git
    cd GeoMindLite
    uv sync
    cd web
    bun install

If the submodule was not initialized:

    git submodule update --init --recursive

## 2. Existing local development

Backend:

    uv run uvicorn geomindlite.server.app:app --host 127.0.0.1 --port 8000

React development server (second terminal):

    cd web
    bun run dev

The Vite server proxies /api requests to the local FastAPI gateway. The browser frontend must not call data providers or LLM APIs directly.

## 3. Existing checks

Backend:

    uv run pytest
    uv run ruff check src tests

Frontend:

    cd web
    bun run check
    bun test
    bun run build

Do not report a command as passing unless it was actually executed in the current checkout. Network-backed scene acquisition tests must use the fake adapter by default.

## 4. Synthetic geospatial fixtures

Analysis tests should create temporary GeoTIFFs with Rasterio and deterministic pixel arrays. Fixtures should cover:
- Float32 and integer data.
- Explicit NoData and internal masks.
- Multiple bands and band descriptions.
- Known CRS, transform and bounds.
- Different grid resolutions/transforms.
- Small polygon, edge-crossing polygon and no-intersection polygon.
- Dated scenes with one missing observation.
- A point on a pixel edge and a point outside the raster.

A 4x4 raster with known values makes expected global and zonal statistics independently calculable. Keep test fixtures tiny and deterministic.

## 5. Mock versus live verification

Label verification honestly:
- **Synthetic verified:** service tested against generated local rasters.
- **Mock verified:** workflow tested with FakeAdapter or mocked LLM.
- **Live verified:** actual provider acquisition and rendering completed.
- **Not run:** no execution.
- **Blocked:** execution prevented by a documented external issue.

A synthetic GeoTIFF test does not prove a real Planetary Computer download works. A fake LLM tool-call test does not prove a real provider response.

## 6. API contract expectations

- Keep Pydantic request models strict (extra="forbid").
- Return stable layer/result IDs, not arbitrary host filesystem paths.
- Long-running work returns HTTP 202 and a job ID.
- Job progress is surfaced through the existing job/SSE infrastructure.
- Use the existing error envelope.
- Do not expose API keys, environment contents, absolute private paths or internal stack traces in API responses.
- Keep frontend API calls inside web/src/lib/api.ts or the established client abstraction.

## 7. Database changes

- Append a new migration; never edit a migration already shipped.
- Migrations must be atomic, idempotent and tested against both a fresh workspace and an existing schema.
- SQLite remains single-writer per process.
- Store large raster/vector artifacts on disk; store metadata and indexes in SQLite.
- Ensure foreign keys and delete semantics preserve or intentionally remove provenance.

## 8. OpenSpec workflow

Every feature change begins with an OpenSpec proposal, design, capability specs and tasks. Validate the change before implementation. During implementation:
- Work through the task list in dependency order.
- Update checkboxes only after verification.
- Keep implementation changes grouped by concern.
- Review the full diff and run relevant checks before committing.
- Do not modify the GeoDataEngine submodule or CropStress Agent repository.

## 9. Desktop development (planned)

The Tauri shell is introduced under src-tauri/. The target lifecycle is:
1. Build React static assets.
2. Build Python sidecar for the target OS/architecture.
3. Bundle sidecar and frontend with Tauri.
4. Start sidecar and wait for its readiness handshake.
5. Launch WebView with runtime API configuration.
6. Exercise workspace create/open, map rendering, analysis, skill execution and graceful shutdown.

The exact commands and supported platform matrix must be verified when the Tauri scaffold is added. Do not copy placeholder commands into release documentation.

## 10. Performance and profiling

For raster operations:
- Record raster dimensions, data type, block layout, operation duration and peak memory.
- Use windowed processing for large rasters.
- Avoid nested parallelism between Python jobs and GDAL.
- Bound the number of simultaneous raster jobs.
- Benchmark on representative local data as well as tiny synthetic fixtures.

For desktop:
- Measure startup time, sidecar readiness time, memory after idle and shutdown time.
- Confirm that no backend process remains after app exit.
