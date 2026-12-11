# GeoMindLite Architecture

**Status:** target architecture for build-geoai-workspace.  
**Audience:** maintainers, contributors, agent implementers and desktop packagers.

## 1. Product definition

GeoMindLite is a local-first geospatial analysis workspace controlled through a map UI and an optional LLM agent. Users acquire satellite data, inspect and manage layers, calculate indices and derived rasters, inspect descriptive statistics across multiple layers, extract basic time series, and automate repeatable routines through user-authored skills.

The LLM is an orchestration and explanation layer. It does not replace deterministic geospatial computation. Numerical outputs are produced by typed tools, carry provenance, and remain reproducible without an LLM.

### In scope

- One React application delivered as a local browser application and a Tauri 2 desktop application.
- One shared Python package and FastAPI gateway.
- GeoDataEngine integration through the existing adapter seam; the submodule remains read-only.
- Raster/vector layer catalogue and map rendering.
- Single-layer and multi-layer descriptive statistics: global/pixel statistics and polygon/ROI zonal statistics.
- Basic point and polygon time-series extraction and charting.
- Raster calculations, common spectral indices, derived analytical layers and user-controlled symbology.
- LLM tool access to inspect layer metadata, request statistics, create time series and explain computed results.
- Natural-language user skill authoring with draft, validation, preview, approval, save and rerun lifecycle.
- Local persistence, background jobs, provenance and offline/mock testing.

### Explicitly out of scope

- Vision-language models, image interpretation by an LLM, visual QA and vision embeddings.
- Advanced time-series modelling: forecasting, anomaly detection, change-point detection, trend inference and phenology models.
- Arbitrary user Python, shell scripts or dynamically imported code as a skill execution mechanism.
- Multi-agent orchestration frameworks.
- Cloud-hosted application, hosted workspaces, multi-user collaboration and remote execution.
- One-file executable packaging as the first desktop distribution target.
- Editing or forking the GeoDataEngine submodule to implement GeoMindLite features.

## 2. Architectural principles

1. **One core, two shells.** React components, API contracts, geospatial services, storage and agent tools are shared.
2. **Local-first and data-sovereign.** User data and derived outputs remain in the configured workspace. Remote access is limited to explicit data-provider and LLM requests.
3. **Gateway-only frontend networking.** React never calls Planetary Computer, LLM providers or third-party tile services directly. All requests pass through the local gateway.
4. **Deterministic analysis.** Raster statistics, calculations, zonal summaries and time-series extraction are Python services, not LLM arithmetic.
5. **Typed tools, not arbitrary execution.** The agent can call only registered, validated tools.
6. **Provenance by construction.** Every derived output records sources, operation, parameters, grid policy, software version and output digest.
7. **Safe defaults.** No silent overwrite, no implicit resampling, no secret persistence in SQLite and no execution of untrusted skill content.
8. **Jobs for long work.** Expensive operations return a job identifier and publish progress/cancellation state.
9. **Compatibility through explicit contracts.** API schemas, tool schemas, persisted workflow versions and layer metadata are versioned.
10. **Graceful degradation.** The application remains a usable GIS workspace when no LLM is configured or available.

## 3. Logical architecture

    React application (one codebase)
       |                         |
    Local browser shell       Tauri 2 shell
       |                         |
       +------ same HTTP API ----+
                    |
             FastAPI local gateway
       auth | jobs | SSE | API validation | static UI
                    |
       +------------+---------------------+
       |            |                     |
    Agent runtime  Geospatial services  Workspace services
    tool registry  raster/vector IO     project/settings
    LLM adapters   stats / indices      layer catalogue
    skill runtime  time-series          provenance / jobs
       |            |                     |
       +------------+---------------------+
                    |
            Workspace filesystem
     SQLite + rasters + vectors + derived data + cache
                    |
       GeoDataEngine adapter (acquisition only)
                    |
           Planetary Computer / STAC

This is the target boundary, not a claim that every box is implemented today.

## 4. Repository boundaries

| Path | Responsibility | Rule |
|---|---|---|
| src/geomindlite/agent/ | Agent loop, typed tool registry, skill runtime | Extend existing bounded loop; no second orchestrator |
| src/geomindlite/scenes/ | GeoDataEngine adapter, acquisition and tile service | Only this seam imports data_engine; vendor remains read-only |
| src/geomindlite/analysis/ | Raster metadata, statistics, raster math, zonal stats, time series | Deterministic domain services |
| src/geomindlite/layers/ | Layer catalogue, metadata, style, provenance links | Owns layer lifecycle, not raster pixel processing |
| src/geomindlite/server/routers/ | HTTP API domains | Validate contracts; delegate to services |
| src/geomindlite/storage/ | SQLite schema and migrations | Append migrations; never edit shipped migrations |
| web/ | Single React + MapLibre application | Browser traffic only to gateway |
| src-tauri/ | Tauri 2 desktop shell | Lifecycle/packaging only; no geospatial logic |
| docs/ | Maintainer and user-facing architecture docs | Keep aligned with OpenSpec |
| openspec/ | Normative capability requirements and changes | Source of truth for behavior |

Do not modify vendor/GeoDataEngine or Thesis_implementation/CropStress Agent.

## 5. Existing implementation to preserve

The current repository already contains:
- FastAPI gateway and API routers under src/geomindlite/server/.
- React 19, Vite, MapLibre, Tailwind 4 and a typed API client under web/.
- A budgeted agent loop, built-in tools, declarative plugin manifests and SSE chat.
- Workspace SQLite storage, versioned migrations and local filesystem object storage.
- A GeoDataEngine adapter in src/geomindlite/scenes/adapter.py.
- Scene registry, background download jobs and raster XYZ tile rendering.
- Secret indirection using an environment-variable name rather than persisting the key.

The current frontend and API are the starting point. Do not rebuild these systems from scratch. Inspect current implementations and tests before changing contracts.

## 6. Layer domain model

A **layer** is a user-visible geospatial resource that can be inspected, styled, analyzed and displayed. It may be:
- An acquired raster band or scene-derived raster.
- A calculated raster such as NDVI.
- A vector layer such as ROI, GeoJSON or supported vector dataset.
- A tabular result such as zonal-statistics output or time-series table.

A layer record should include:
- Stable ID, display name, kind and media/driver type.
- Workspace-relative data location (never an arbitrary external path).
- CRS, bounds and geometry type if applicable.
- Raster dimensions, transform, band descriptions, dtype and NoData where applicable.
- Acquisition/observation time or time range when known.
- Source scene/asset references.
- Derived-operation provenance.
- Style document and visibility state.
- Created/updated timestamps and content digest.

Layer metadata must be inspectable without reading the full raster into memory.

## 7. Agent analysis contract

For analytical requests, the LLM should:
1. Resolve layer references against the current workspace catalogue.
2. Check requested layers and spatial/temporal coverage.
3. Ask a concise clarification only when a required target, band, date range or statistic is ambiguous.
4. Call deterministic analysis tools with explicit layer IDs, band IDs, target geometry/ROI and processing policy.
5. Receive structured results with units, valid-pixel counts, warnings and provenance IDs.
6. Explain the result and cite generated analysis record/layer IDs.
7. Never fabricate missing values or silently change CRS, resolution, mask, resampling policy or temporal coverage.

The model may plan and summarize. It must not calculate statistics by visually estimating map colors or reasoning over unverified metadata.

## 8. Persistence and provenance

Large binary outputs live on disk; SQLite stores indexes and metadata. A derived output is written to a temporary path, validated, hashed, then atomically moved into the workspace. Its manifest records:
- Operation ID and operation schema version.
- Ordered input layer IDs and input digests.
- Operation name and normalized parameters.
- ROI/geometry reference or geometry digest.
- Target CRS, affine transform, dimensions and resolution.
- Resampling, mask and NoData policy.
- Software/build version and creation time.
- Output path, media type and SHA-256 digest.
- Warnings and validation results.

The lineage graph must answer: "Which inputs and settings produced this layer?"

## 9. Runtime and packaging

### Local browser application
- FastAPI binds to loopback by default.
- The production React build is served by the same local gateway origin.
- Development uses Vite with a proxy to the gateway.
- A browser session uses a local session token where required; tokens are not embedded into public static assets.
- No remote deployment is required.

### Tauri desktop
- Tauri 2 embeds the same React production build.
- The Rust shell starts and supervises the Python backend sidecar.
- The backend binds to loopback only and selects an available port.
- The shell and sidecar establish a per-launch random session secret through a private startup handshake.
- Closing the desktop app stops the sidecar and its jobs cleanly.
- Workspace selection and native file dialogs are desktop-shell responsibilities; geospatial logic remains in Python.
- First packaging target is an inspectable onedir sidecar bundle. One-file packaging is deferred.

See local-runtime.md.

## 10. Security model

- Bind the gateway to 127.0.0.1, not 0.0.0.0, by default.
- Require a random per-run bearer token for non-health API routes in desktop/production local mode.
- Validate Origin/host policy and reject DNS-rebinding/foreign-host requests.
- Never put LLM keys in React localStorage, frontend bundles, SQLite, logs or API responses.
- Keep secrets in the OS credential store for desktop when available; local-web runtime keys remain memory/environment-only unless explicitly stored by the operator.
- Skills are declarative data, not code. Validate schema, tool allowlist, references, step limits and output paths before execution.
- Never pass user/LLM text to a shell. Existing plugin CLI tools remain separately governed by the plugin-manifest policy.
- Treat tool results, layer metadata, filenames, documents and skill descriptions as untrusted input to the LLM.
- Limit file access to the active workspace and explicit user-selected import locations.
- Record user approval for operations that overwrite, delete, export or make external requests.

## 11. Performance and resource constraints

- Process rasters window-by-window; avoid loading large scenes fully into RAM.
- Use Rasterio/GDAL block windows and overviews when possible.
- Calculate statistics with masks and bounded histograms; document approximation if a sampled algorithm is used.
- Reuse compatible grids; require explicit resampling when grids differ.
- Use background jobs for large calculations and downloads.
- Bound concurrency to protect laptop memory and GDAL handles.
- Cache results by input digests plus normalized parameters; invalidate on data changes.
- Avoid parallel writes to the same SQLite workspace.
- Provide cancellation checks between windows and processing stages.

## 12. Quality gates

A feature is not complete until:
- Unit tests cover numerical edge cases and CRS/NoData behavior.
- Integration tests use synthetic GeoTIFFs and a fake acquisition adapter.
- API tests verify validation, auth, jobs and error envelopes.
- Frontend tests cover state and API handling.
- Tauri lifecycle tests cover backend startup, readiness, shutdown and failure.
- Mock/synthetic verification is explicitly labeled; it is not represented as a live Planetary Computer test.
- Backend pytest/ruff and frontend type-check/tests/build pass for affected areas.
- Desktop bundle is built and smoke-tested on each supported OS before release.

## 13. Decision log

| Decision | Rationale |
|---|---|
| React Local Web and Tauri both supported | Browser convenience and native desktop distribution share one UI |
| Python remains the geospatial backend | Existing Rasterio/GeoPandas/GeoDataEngine ecosystem and current code |
| GeoDataEngine stays read-only | Stable dependency boundary; fixes belong upstream |
| Existing agent loop is extended | It already has budgets, tool schemas, SSE and untrusted-output handling |
| Natural-language skill authoring compiles to a constrained workflow DSL | User-friendly while preventing arbitrary code execution |
| Time series remains basic | Deliver reliable extraction and charts before advanced modelling |
| Vision is deferred | Avoid expanding the first implementation and model/security surface |
| Tauri packages the backend as sidecar | Keeps desktop shell thin and geospatial stack in Python |
