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
- [x] 9.4 Add native workspace folder picker and least-privilege Tauri capabilities. Compiles in CI; native GUI interaction still requires desktop-host verification.
- [ ] 9.5 Bundle React assets and onedir Python sidecar with GDAL/PROJ runtime assets.
- [x] 9.6 Verify Debian package assembly and content inspection in CI run 48853122248; the .deb artifact was uploaded. Installed-package desktop smoke remains pending.
- [ ] 9.7 Verify Fedora AppImage build, embedded payload inspection and artifact upload; then test first launch on Fedora.

## 10. Documentation, quality and delivery
- [x] 10.1 Update README and execution handoff with current CI evidence, native picker, chart/export and packaging limitations.
- [x] 10.2 Run backend Ruff + pytest (107 passed) and frontend TypeScript + Vitest + Vite build in CI run 48848184976.
- [ ] 10.3 Run mock end-to-end workflow: import/acquire → layers → multi-layer stats → index → style → time series → create/run skill.
- [ ] 10.4 Run live data smoke separately and label it live; do not conflate with mock verification.
- [ ] 10.5 Review full diff, update task/status docs, group related changes into meaningful commits, and publish branch/PR for review.

## 11. Execution evidence and remaining work (2026-12-11)

The repository was developed through GitHub remote commits on feat/geoai-workspace-platform. The branch has no verified local working-tree/submodule inspection in this session; do not infer local checkout state.

- [ ] 11.1 Inspect local checkout, branch, working tree and submodule before local/native execution.
  - git status --short --branch && git log -5 --oneline --decorate && git submodule status
- [x] 11.2 Execute backend, frontend, browser and desktop CI checks on GitHub Actions (green run 48848184976; see handoff). This is CI evidence, not a local workstation run.
- [x] 11.3 Implement Analysis and Skills React workflows and run mocked Playwright happy-path coverage.
- [ ] 11.4 Complete Web/Tauri production runtime lifecycle, native folder selection, child crash handling, installer packaging and native GUI verification.
- [x] 11.5 Add GitHub Actions jobs for Python, frontend, mocked Playwright and Linux sidecar/Tauri Debian packaging; green run 48848184976.
- [ ] 11.6 Run local real-data and live MPC smoke tests; no real-data result is claimed.

## 12. Remote implementation and UI coverage

- [x] 12.1 TypeScript, Vitest and Vite production build pass in GitHub Actions.
- [x] 12.2 Add synthetic GeoTIFF integration coverage for ROI statistics and ROI time-series results alongside existing layer/statistics/index tests.
- [ ] 12.3 Complete deterministic Skills draft/validation/save/execute/history integration against a real backend (LLM boundary may be mocked).
- [ ] 12.4 Complete Analysis style controls, time-series chart and export. Current UI submits point/ROI extraction jobs and displays returned observations.
- [x] 12.5 Add browser-level Analysis statistics/index and Skills draft/save/run happy-path tests. These tests mock the gateway and are not real-backend E2E.

## 14. Runtime adapter and UI verification

- [x] 14.1 Browser same-origin and injected desktop runtime adapter are covered by Vitest and production build.
- [x] 14.2 Verify ROI statistics and ROI time-series jobs with backend synthetic GeoTIFF fixtures; point sampling remains covered by existing analysis integration tests.
- [x] 14.3 Connect Tauri shell bootstrap to the runtime adapter; packaged sidecar startup/auth handshake passes CI smoke.
- [x] 14.4 Remove persistent localStorage credential handling; session credentials are memory-only.

## 15. CI verification evidence

- [x] 15.1 Add GitHub Actions backend/frontend workflow.
- [x] 15.2 Ruff and Python test suite pass in CI (105 passed on green run 48830558363).
- [x] 15.3 TypeScript, Vitest and Vite production build pass.
- [x] 15.4 Remove pytest asyncio-marker warnings; latest CI reports 107 passed without the previous warnings.
- [x] 15.5 Add Playwright mocked browser tests and Linux sidecar/Tauri compile job; green run 48830558363.

## 16. Desktop map runtime and test hygiene

- [x] 16.1 Route basemap and scene tile templates through the active runtime API origin.
- [x] 16.2 Attach the ephemeral bearer token to MapLibre gateway API requests only; never to external tile hosts.
- [x] 16.3 Add Vitest coverage for desktop tile URL resolution and API-only token forwarding.
- [x] 16.4 Confirm tile URL/auth regression tests pass in latest frontend CI.
- [x] 16.5 Confirm pytest warning cleanup; 107 tests pass without the previous marker warnings.

## 17. Latest delivery (2026-12-11)

- Branch: feat/geoai-workspace-platform
- Latest verified source commit: be8e85a0355f04519b7652c509ad8624d6030808
- Verified CI run: [48848184976](https://github.com/Mahdikalantari555/GeoMindLite/actions/runs/48848184976) — all four jobs passed.
- Verified: Ruff + 107 pytest tests; TypeScript, Vitest, Vite build; 2 Playwright mocked-gateway tests; PyInstaller sidecar startup/auth smoke; Rust formatting, cargo check and lifecycle tests; Debian package build, content inspection and artifact upload.
- Artifact: `geomindlite-linux-deb` (about 331 MiB).
- Not verified: native Tauri window launch, installed .deb runtime, AppImage, real MPC archive, real-backend Playwright.


## 18. Latest verified CI and Debian artifact (2026-12-11)

- [x] 18.1 Confirm all four CI jobs pass on branch head `be8e85a0355f04519b7652c509ad8624d6030808` (run [48848184976](https://github.com/Mahdikalantari555/GeoMindLite/actions/runs/48848184976)).
- [x] 18.2 Confirm Debian package content inspection and artifact upload (`geomindlite-linux-deb`).
- [ ] 18.3 Install and launch the Debian package on a desktop Linux host; exercise native folder selection.
- [ ] 18.4 Verify AppImage build and embedded payload inspection in latest CI; install and launch the artifact on Fedora.
- [ ] 18.5 Run real MPC archive smoke and real-backend browser E2E.


## 19. Fedora AppImage packaging update (2026-12-11)

- [x] 19.1 Configure CI to build DEB and AppImage in one Tauri invocation.
- [x] 19.2 Install libfuse2t64 and squashfs-tools; enable APPIMAGE_EXTRACT_AND_RUN for linuxdeploy.
- [ ] 19.3 Verify AppImage artifact generation, embedded application/sidecar payload and upload as geomindlite-linux-appimage.
- [ ] 19.4 Download and launch on Fedora; verify WebKitGTK, native workspace picker, backend lifecycle and real-data use.


## 20. Scope decision — desktop deferred (2026-12-12)

Desktop packaging and native launch are out of the current delivery scope. The desktop CI job is disabled; do not mark any desktop packaging or native-runtime task complete based on the failed AppImage attempts.

- [ ] 20.1 Resume desktop work only after explicit project prioritization.
- [ ] 20.2 Reinspect the actual Tauri/linuxdeploy output tree before changing packaging logic.
- [ ] 20.3 Produce and inspect a real Linux artifact, including executable, sidecar and native-library closure.
- [ ] 20.4 Verify installation and GUI launch on Fedora, including WebKitGTK, native folder selection and sidecar lifecycle.
