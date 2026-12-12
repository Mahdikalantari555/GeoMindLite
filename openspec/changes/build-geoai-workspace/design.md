# Design — build-geoai-workspace

## 1. Context and current state

The repository is a single Python 3.12 package plus one React 19/MapLibre frontend. FastAPI exposes the gateway API. The agent already has an 8-iteration/25-tool-call/120-second budget, typed built-in tools, declarative plugin manifests, SSE events and untrusted tool-output wrapping. Workspace storage uses SQLite migrations and filesystem objects. Scene acquisition is isolated behind src/geomindlite/scenes/adapter.py, which is the only GeoDataEngine import seam. Scene downloads are background jobs and raster tiles are served by the gateway.

The latest observed main commit is 6833f7965d8c87d0ea360c331fd151d568670089. The current frontend change has code committed but its own task checkboxes/live tile verification and archive state are not fully synchronized with status.md. Resolve that validation discrepancy without rewriting historical migration or archived change artifacts.

## 2. Goals

- Preserve one shared application across local browser and desktop.
- Make geospatial analysis deterministic, testable, memory-bounded and provenance-aware.
- Let the LLM orchestrate analysis tools and explain structured outputs.
- Let users create safe repeatable routines using natural language.
- Keep the system useful without an LLM.
- Keep the first time-series implementation intentionally basic.

## 3. Architecture decisions

### D1. Shared React application, two runtime adapters

Keep web/ as the only UI codebase. Introduce a small runtime adapter interface so workspace selection, API base URL, session token bootstrap, external links and runtime metadata can differ without branching feature components. Browser mode uses same-origin gateway APIs. Tauri mode uses the Tauri WebView and a locally supervised Python sidecar.

### D2. Python remains the geospatial execution plane

Rasterio/GDAL, Shapely/GeoPandas and GeoDataEngine remain in Python. Tauri Rust code owns lifecycle, native dialogs, secure bootstrap and packaging only. Do not implement raster math in Rust or duplicate analysis in TypeScript.

### D3. Layer catalogue is distinct from scene registry

A scene represents an acquisition record; a layer is an analyzable/displayable data resource. Add a layer table/metadata model that links to scene or asset sources. Scene registration should create or discover layer entries for supported bands. Derived raster and tabular outputs also become layers/results.

### D4. Windowed raster analysis

Use Rasterio block windows and explicit masks. Global and zonal statistics share a streaming accumulator. Exact median/percentile computation may require a bounded-memory strategy; the API records whether a value is exact or approximate. Never return fabricated zeros for empty masks.

### D5. Multi-layer summary versus pixelwise operations

A multi-layer summary returns independent statistics for each selected layer/band and comparison metadata. Pixelwise math is a separate operation that validates grids or requires explicit alignment parameters. A summary request must never silently resample.

### D6. Safe raster expression language

Parse expressions to a restricted AST with a fixed operator/function set. Map names to selected layer/band IDs. No Python eval, dynamic import, shell or user code. NoData and invalid arithmetic propagate to output masks.

### D7. Basic time series only

Extract one point sample or one polygon statistic per dated observation. Return explicit gaps and metadata. Do not add forecasting, anomaly detection, trend analysis or change detection in this change.

### D8. Natural-language skills compile to a declarative DSL

The LLM produces a candidate skill document. The backend validates it against a strict schema, safe-tool allowlist, step/time/output budgets and reference rules. Users review and approve before save. The deterministic runner executes saved skills without requiring an LLM. No generated Python/JS/shell code.

### D9. Extend the existing agent, not a new framework

Add typed tools to the current registry and retain tool-call budgets, output wrapping, SSE and explicit failure events. Add result IDs/provenance so the agent can reference computed outputs.

### D10. Tauri 2 sidecar lifecycle

Use Tauri 2 with a Python sidecar bundle. The sidecar binds loopback on a dynamically assigned port, exposes a readiness handshake, and requires a random per-launch token. Rust supervises process lifecycle and passes only narrow runtime configuration. First packaging target is onedir.

### D11. Keep current provider abstraction stable

Inspect qa/llm.py before provider changes. Preserve current OpenAI-compatible HTTP path and add a provider adapter boundary for additional providers. Use LiteLLM SDK only if required provider coverage is not achievable cleanly through existing compatibility. Keys remain secret-indirected and are never persisted in workspace SQLite or returned to the frontend.

### D12. GeoDataEngine remains read-only

Use the current adapter and FakeAdapter seam. Any unsupported output format/band metadata is handled in GeoMindLite's adapter. Do not modify vendor/GeoDataEngine.

## 4. Proposed module boundaries

- geomindlite/layers/: layer registry, metadata extraction, style persistence, lineage.
- geomindlite/analysis/: raster inspection, statistics, zonal stats, expression parsing, index calculation, time series.
- geomindlite/skills/: Pydantic DSL, authoring service, validator, runner, version store.
- geomindlite/server/routers/layers.py, analysis.py, skills.py: typed HTTP boundary.
- web/src/views/LayersView.tsx, AnalysisView.tsx, TimeSeriesView.tsx, SkillsView.tsx: user workflows; exact layout may reuse current Acquire panel.
- src-tauri/: Tauri 2 shell and sidecar config.

These are proposed boundaries; implementation should follow existing naming conventions after inspecting the full source and tests.

## 5. Data and API model

All requests use stable layer IDs and typed target descriptors. Never accept arbitrary absolute paths from the agent. User file import is an explicit user action; the server copies/ingests into workspace-owned storage.

Long-running calculations use the existing job registry and SSE bus. Small metadata reads may be synchronous. Analysis responses include result ID, structured values, warnings and provenance. Derived outputs are first written to a temporary file, validated, hashed and atomically registered.

Database changes append a migration. The exact table layout is chosen after inspecting the current schema and foreign-key behavior. Likely entities: layer, analysis_result, derived_operation, skill, skill_version and skill_run. Avoid duplicating existing asset/scene tables.

## 6. Security and trust

- Loopback-only production binding and hardened local API auth/origin validation.
- Per-launch token for Tauri; no token in URL/localStorage.
- OS keyring for desktop secrets where supported; environment indirection remains the backend compatibility contract.
- Skill drafts are untrusted LLM output; schema validation and allowlisting happen server-side.
- No arbitrary code execution, shell invocation or unbounded loops in skills.
- Tool outputs are untrusted content to the LLM.
- Explicit confirmation for destructive, overwrite, download or external operations.
- Workspace path containment for all layer and file operations.

## 7. Migration and compatibility

- Append-only SQLite migration.
- Existing scenes and assets remain readable.
- Existing API routes and frontend workflows remain functional.
- Existing plugin manifests retain their current policy; user skills are a distinct, safer workflow format and must not be translated into arbitrary module plugins.
- React dev server behavior remains unchanged.
- Browser mode remains independently usable if Tauri is not installed.

## 8. Risks and mitigations

| Risk | Mitigation |
|---|---|
| Tauri sidecar packaging of GDAL/PROJ is brittle | Onedir first, per-OS CI, inspect bundled shared libs/data |
| Local API exposed to hostile websites | Random token, strict origin/host checks, loopback-only, DNS-rebinding tests |
| Large raster statistics exhaust RAM | Windowed IO, bounded algorithms, job limits and cancellation |
| CRS/grid mismatch creates misleading comparison | Explicit compatibility checks and opt-in alignment |
| Generated skills become code execution | Declarative DSL, strict allowlist, no eval/import/shell |
| Skill/tool schema changes break saved workflows | Versioned schemas and compatibility validation |
| LLM fabricates analysis | Deterministic tools, structured result IDs, provenance, explicit missing-data states |
| Existing API/database regressions | Append-only migration, compatibility tests, migration from current workspace fixture |

## 9. Implementation sequence

1. Resolve current repository state and outstanding frontend/live-tile verification.
2. Add layer catalogue and safe metadata inspection.
3. Implement global and zonal statistics plus multi-layer summary.
4. Implement raster expressions, indices, derived output registration and style metadata.
5. Implement basic time-series extraction and chart-ready UI.
6. Add typed agent tools for layers and analysis.
7. Add user skill DSL, validator, natural-language authoring, approval and runner.
8. Add React workflows and end-to-end synthetic tests.
9. Add local production static serving and harden local gateway auth.
10. Add Tauri 2 shell, sidecar startup/handshake/shutdown and native workspace selection.
11. Build and smoke-test on the first supported OS; document remaining platform gaps.

## 10. Conservative defaults

- Time series uses point sampling or polygon mean; no trend/model analysis.
- Statistics default to exact where feasible; approximation is always disclosed.
- No automatic resampling for summary; alignment is explicit for pixelwise math.
- Skills are sequential, typed and bounded; no loops/conditionals in v1.
- Web and desktop share one workspace schema and API.
- Vision is deferred without adding vision-specific dependencies now.
