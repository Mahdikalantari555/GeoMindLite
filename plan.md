# GeoMindLite — Product and Engineering Plan

**Plan:** build-geoai-workspace  
**Created:** 2026-12-11  
**Target repository:** Mahdikalantari555/GeoMindLite  
**Status:** planning baseline; implementation not started in this plan commit.

## 1. Confirmed product decisions

- Two supported shells: React Local Web and Tauri Desktop.
- One shared React codebase, one Python/FastAPI backend, one workspace schema.
- Layer statistics: global/pixel descriptive statistics and polygon/ROI zonal statistics.
- Multi-layer statistics: side-by-side summaries and explicit compatibility reporting.
- Time series: basic point and polygon/ROI extraction plus chart/export only.
- User skills: created from natural-language descriptions, reviewed and approved, then saved as declarative workflows.
- Vision and advanced temporal modelling are deferred.
- GeoDataEngine is consumed as a read-only submodule. CropStress Agent is inspiration only and is not modified.

## 2. Product workflow

    Acquire / import data
           |
           v
    Discover and register layers
           |
           +--> Inspect metadata / customize style
           |
           +--> Global + zonal + multi-layer statistics
           |
           +--> Calculate index / raster expression
           |          |
           |          v
           |     Derived analytical layer
           |
           +--> Basic point/ROI time series --> chart / CSV
           |
           v
    Ask Agent to orchestrate and explain
           |
           +--> Create natural-language skill draft
                        |
                        v
                 Validate + preview
                        |
                  User approval
                        |
                        v
                 Save versioned skill
                        |
                        v
                 Rerun routine later

## 3. Implementation phases and exit gates

### Phase 0 — Baseline and reconciliation
- Inspect implementation checkout branch, worktree, submodule, instructions and tests.
- Resolve mismatch between status.md and add-studio-frontend/tasks.md.
- Verify current map tile rendering with a live local raster; keep live provider acquisition separate.
- Record baseline test results.

**Exit gate:** current main baseline is reproducible and no unrelated user changes are overwritten.

### Phase 1 — Layer catalogue
- Separate scene acquisition records from displayable layer records.
- Add metadata inspection and safe workspace-relative file access.
- Register supported bands from acquired scenes.
- Persist style metadata and lineage.

**Exit gate:** acquired and synthetic layers can be listed, inspected, styled and rendered through gateway tiles.

### Phase 2 — Statistics and derived layers
- Implement windowed global stats, zonal stats and multi-layer descriptive summaries.
- Implement safe raster expressions and selected common spectral indices.
- Write derived rasters atomically and register them with complete provenance.

**Exit gate:** known synthetic rasters return exact expected stats; invalid values/NoData and CRS mismatch are handled; derived outputs reopen and render.

### Phase 3 — Basic time series
- Extract point samples or polygon statistics from dated layers.
- Preserve missing observations and chart-ready metadata.
- Add CSV/JSON export.

**Exit gate:** deterministic synthetic multi-date test passes, including missing dates and heterogeneous grids.

### Phase 4 — Agent geospatial tools
- Add typed tools for layers, statistics, index calculation, styles and time series.
- Enforce stable IDs, bounded execution, structured results and provenance.
- Extend agent instructions to distinguish tool results from assumptions.

**Exit gate:** mocked agent can plan and execute the full analysis workflow and correctly report missing data.

### Phase 5 — Natural-language user skills
- Define a strict versioned workflow DSL.
- Generate drafts from natural language.
- Validate tool allowlists, typed inputs, references and budgets.
- Require preview and explicit approval.
- Execute deterministically and preserve immutable versions/run history.

**Exit gate:** supported routine can be authored, saved, run without an LLM, edited into a new version and audited; adversarial payloads cannot execute code.

### Phase 6 — React analysis and skills UI
- Add layer browser, multi-layer stats, zonal stats, raster calculator, symbology, time-series chart and skills management.
- Keep the map persistent and agent chat connected to selected layers/results.
- Provide empty/error/progress states.

**Exit gate:** complete synthetic end-to-end browser workflow works with no external LLM requirement (mock agent where needed).

### Phase 7 — Local web production runtime
- Serve production React build from local gateway.
- Harden loopback auth, origin/host validation and one-run token bootstrap.
- Keep Vite development behavior.

**Exit gate:** local browser app runs independently of Tauri and rejects unauthorized cross-origin requests.

### Phase 8 — Tauri desktop
- Add Tauri 2 shell and runtime adapter.
- Start/supervise Python sidecar with dynamic port and secure readiness handshake.
- Add native workspace selection.
- Build onedir sidecar and include GDAL/PROJ assets.

**Exit gate:** desktop starts, opens workspace, performs map/statistics/time-series/skill workflows, and exits without orphan processes on the first declared platform.

### Phase 9 — Hardening and release
- Run full backend/frontend checks, security review, performance tests and desktop smoke tests.
- Review dependency licenses and packaging notices.
- Update docs and status to distinguish implemented, tested, live-tested and packaged.
- Commit related changes atomically and publish a review branch/PR for material runtime changes.

**Exit gate:** documented release candidate with reproducible build instructions and known platform limitations.

## 4. Engineering constraints

- Preserve existing API contracts unless an explicit compatibility migration is included.
- Append SQLite migrations; do not edit prior migrations.
- Keep SQLite single-writer and use existing job/SSE infrastructure.
- Raster operations must be windowed and bounded in memory.
- No silent resampling, gap filling or implicit overwrite.
- Do not use eval, exec, shell, dynamic import or user code for raster expressions or skills.
- Keep API keys out of browser storage and SQLite.
- Keep vendor/GeoDataEngine read-only.
- Do not modify CropStress Agent.
- Vision and advanced temporal models remain deferred.

## 5. Risks to resolve during implementation

1. **Layer registration semantics:** current scene table and asset table overlap in purpose; define stable foreign keys without duplicating provenance.
2. **Raster percentiles:** exact percentiles on very large rasters may need disk-backed processing; disclose approximation if used.
3. **Band mapping:** sensor-specific naming and scale/offset metadata must be resolved from actual acquisition metadata.
4. **Local API security:** loopback is not a security boundary; per-run token and host/origin checks are mandatory.
5. **Tauri sidecar packaging:** GDAL/PROJ and native wheels require platform-specific builds and smoke tests.
6. **Skill evolution:** saved skills must be versioned and fail closed when tool contracts change.

## 6. Delivery strategy

Use a dedicated branch because this change introduces a new desktop runtime and security boundary. Keep implementation commits grouped by coherent concern (analysis core, agent/skills, frontend, runtime/packaging), not one commit per file. Do not merge a risk-bearing PR without explicit approval.
