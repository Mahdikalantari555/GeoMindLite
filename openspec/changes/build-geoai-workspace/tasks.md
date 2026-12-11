# Tasks — build-geoai-workspace

> Planning baseline only. Check a task only after the implementation exists and its verification has run.

## 0. Repository baseline and existing frontend reconciliation
- [ ] 0.1 Inspect implementation checkout branch, working tree, submodule status, latest commits, CI and repository instructions.
- [ ] 0.2 Reconcile add-studio-frontend task/archive state with actual code and live tile smoke result; do not rewrite historical migrations.
- [ ] 0.3 Capture baseline pytest, ruff, TypeScript, Vitest and Vite build results before feature edits.

## 1. Layer catalogue and metadata
- [ ] 1.1 Design layer/analysis provenance entities against current SQLite schema and asset/scene foreign-key semantics.
- [ ] 1.2 Add append-only migration for layer records, metadata, style, analysis results and lineage as justified by final model.
- [ ] 1.3 Implement safe workspace-relative path resolution and raster/vector metadata inspection.
- [ ] 1.4 Register acquired scene bands as layers through the existing GeoDataEngine adapter boundary.
- [ ] 1.5 Add layer list/inspect/style APIs and unit/integration tests.

## 2. Deterministic statistics
- [ ] 2.1 Implement windowed global raster statistics with masks, NoData, NaN/Inf handling and stable accumulators.
- [ ] 2.2 Implement zonal statistics with CRS validation/reprojection and explicit pixel inclusion policy.
- [ ] 2.3 Implement multi-layer summaries and compatibility/coverage reporting without silent resampling.
- [ ] 2.4 Add typed analysis results, provenance and background jobs for long operations.
- [ ] 2.5 Add synthetic GeoTIFF tests for exact expected values, empty masks, edge geometries and large/windowed rasters.

## 3. Raster calculations and presentation
- [ ] 3.1 Implement a safe expression parser/AST and reject arbitrary code constructs.
- [ ] 3.2 Implement supported normalized-difference and common index operations with sensor band mapping, scale/offset and NoData semantics.
- [ ] 3.3 Write derived outputs atomically, validate them, hash them and register them as layers.
- [ ] 3.4 Implement style schema and persistence for single-band stretch, palettes, RGB, opacity and NoData transparency.
- [ ] 3.5 Add tests proving style changes do not mutate source values/digests and invalid expressions are rejected.

## 4. Basic time series
- [ ] 4.1 Implement date/layer collection resolution and stable point sampling.
- [ ] 4.2 Implement polygon/ROI zonal extraction with selected statistic and valid-pixel metadata.
- [ ] 4.3 Preserve missing dates/NoData as explicit gaps; return chart-ready series and CSV/JSON export.
- [ ] 4.4 Add synthetic multi-date tests including different grids and missing observations.

## 5. Agent integration
- [ ] 5.1 Add typed tools for layer list/inspect, multi-layer statistics, zonal stats, raster/index calculation, style update and time-series extraction.
- [ ] 5.2 Extend agent system guidance so it resolves layer IDs, checks assumptions, uses deterministic tools and cites result IDs.
- [ ] 5.3 Add tests for tool schemas, budget exhaustion, invalid references, errors and untrusted output.
- [ ] 5.4 Verify all large tool operations return jobs and progress events.

## 6. User-created skills
- [ ] 6.1 Define versioned skill DSL and strict Pydantic schemas.
- [ ] 6.2 Implement safe-tool allowlist, static reference/type validation and resource budgets.
- [ ] 6.3 Implement natural-language draft generation and unsupported-step handling.
- [ ] 6.4 Implement preview, explicit save approval, immutable versions and repair status.
- [ ] 6.5 Implement deterministic runner, side-effect confirmation, cancellation and audit history.
- [ ] 6.6 Add adversarial tests proving no eval/exec/import/shell or path escape is possible.

## 7. React workflows
- [ ] 7.1 Add layer catalogue and layer details/metadata panel.
- [ ] 7.2 Add multi-layer statistics and ROI zonal-statistics workflow.
- [ ] 7.3 Add raster/index calculator and derived-layer registration UI.
- [ ] 7.4 Add symbology editor and legend.
- [ ] 7.5 Add basic time-series target/layer selection, chart, gaps and export.
- [ ] 7.6 Add natural-language skill draft/preview/approve/save/run/history UI.
- [ ] 7.7 Add tests for API client, state transitions, error and empty states, and accessibility basics.

## 8. Local web production runtime and security
- [ ] 8.1 Serve built React app from FastAPI with safe static-root resolution and API-first routing.
- [ ] 8.2 Implement loopback-only production launch and per-run token bootstrap.
- [ ] 8.3 Add host/origin validation, DNS-rebinding protections, no wildcard production CORS and auth regression tests.
- [ ] 8.4 Verify local browser mode works without Tauri installed.

## 9. Tauri desktop
- [ ] 9.1 Scaffold Tauri 2 shell and a narrow runtime adapter in React.
- [ ] 9.2 Implement Python sidecar startup, dynamic port, readiness handshake, per-run token and bounded logs.
- [ ] 9.3 Implement clean shutdown, startup timeout/failure handling and orphan-process regression tests.
- [ ] 9.4 Add native workspace folder picker and least-privilege Tauri capabilities.
- [ ] 9.5 Bundle React assets and onedir Python sidecar with GDAL/PROJ runtime assets.
- [ ] 9.6 Build and smoke-test the declared first platform; document untested platforms explicitly.

## 10. Documentation, quality and delivery
- [ ] 10.1 Keep architecture docs, API examples, setup instructions and security model aligned with shipped behavior.
- [ ] 10.2 Run uv run pytest, uv run ruff check src tests, cd web && bun run check && bun test && bun run build.
- [ ] 10.3 Run mock end-to-end workflow: import/acquire → layers → multi-layer stats → index → style → time series → create/run skill.
- [ ] 10.4 Run live data smoke separately and label it live; do not conflate with mock verification.
- [ ] 10.5 Review full diff, update task/status docs, group related changes into meaningful commits, and publish branch/PR for review.

## 11. Execution evidence and environment blockers (2026-12-11)

The GitHub branch and starting commit were inspected remotely. The current execution environment did not provide a checked-out repository, shell, Python/Bun/Rust toolchains, browser, or CI runner. Therefore these tasks are intentionally **not marked complete**:

- [ ] 11.1 Obtain a local/Codex checkout of `feat/geoai-workspace-platform`; verify `git status`, upstream, submodule state, and latest HEAD.
  - Command: `git status --short --branch && git log -5 --oneline --decorate && git submodule status`
  - Expected: correct branch, understood local modifications, and known submodule revision.
  - Prerequisite: repository checkout with Git access.
- [ ] 11.2 Run and record baseline backend/frontend checks before edits.
  - Commands: `uv sync --group dev && uv run pytest && uv run ruff check src tests`; then `cd web && bun install --frozen-lockfile && bun run check && bun test && bun run build`.
  - Expected: actual exit codes and captured output; fix baseline defects before attributing failures to new work.
  - Prerequisite: Python 3.12, uv, Bun, dependency/network access.
- [ ] 11.3 Implement and test Analysis and Skills React workflows against current router contracts.
  - Expected: functional workflows and component tests, not render-only assertions.
  - Prerequisite: checkout and executable frontend/backend toolchains.
- [ ] 11.4 Implement shared Web/Tauri runtime, Tauri v2 shell, sidecar, and Linux packaging.
  - Expected: independent Web mode; desktop readiness/auth handshake; graceful and failure shutdown; reproducible package.
  - Prerequisite: Rust/Tauri toolchain, PyInstaller, GDAL/PROJ packaging dependencies, Linux build runner.
- [ ] 11.5 Add Playwright E2E and GitHub Actions; run workflow and inspect artifacts.
  - Expected: real backend + frontend E2E with deterministic fixtures; reports/traces/logs on failure.
  - Prerequisite: Playwright browser dependencies and GitHub Actions execution permissions.
- [ ] 11.6 Run local real-data and native desktop smoke tests; record platform and dataset details.
  - Expected: measured outputs and known limitations; no synthetic test represented as real-data verification.
  - Prerequisite: user-provided local raster data and desktop-capable Linux environment.


## 12. Remote source implementation (2026-12-11)

- [ ] 12.1 Run TypeScript, Vitest and Vite build against the Analysis/Skills UI commit `bcbdce6`; fix all failures.
- [ ] 12.2 Exercise Analysis workflows with synthetic GeoTIFF fixtures: layer catalogue, multi-layer statistics and NDVI/SAVI/EVI job completion.
- [ ] 12.3 Exercise Skills draft → inspect/edit → server validation/save → execute → history with a configured test LLM or deterministic draft fixture.
- [ ] 12.4 Complete remaining Analysis UX: ROI selection, time-series extraction/chart/export, layer style controls and structured result rendering.
- [ ] 12.5 Run browser-level tests for Analysis and Skills empty/loading/error/success states.


## 14. Runtime adapter and UI verification (2026-12-11)

- [ ] 14.1 Verify the browser and injected desktop runtime adapter with Vitest and production build.
- [ ] 14.2 Verify ROI statistics and point/ROI time-series workflows with backend synthetic raster fixtures.
- [ ] 14.3 Connect the Tauri shell to the injected bootstrap contract and verify ephemeral token lifecycle.
- [ ] 14.4 Remove any remaining localStorage-based credential handling from all frontend paths.


## 15. CI verification evidence (2026-12-11)

- [x] 15.1 Add GitHub Actions backend/frontend workflow.
- [x] 15.2 Pass Ruff and the complete Python suite (104 passed).
- [x] 15.3 Pass TypeScript, Vitest and Vite production build.
- [ ] 15.4 Remove 12 pytest warnings caused by module-level asyncio marks on synchronous tests.
- [ ] 15.5 Add Playwright browser tests and desktop/native runtime jobs.
