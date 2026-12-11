# Execution Handoff — Web, Desktop, and CI Completion

Date: 2026-12-11
Target branch: `feat/geoai-workspace-platform`
Verified starting commit: `a3214086a3adac2de776704dac196b4f315c60b2`

## Remotely verified repository state

- The target branch resolves to the starting commit above.
- Raster analysis and Skills backend modules and initial tests are present.
- `web/src/App.tsx` currently exposes Acquire, Knowledge, and Settings; Analysis and Skills views are absent.
- `web/package.json` contains Vitest but no Playwright dependency or E2E scripts.
- The recursive repository tree contains no `.github/workflows/`, `src-tauri/`, or Tauri configuration/sidecar packaging project.
- Architecture documents describe the intended Web/Tauri design; they do not implement it.

## Execution limitation

This session has GitHub repository read/write APIs but no checked-out working tree, shell, Python/Bun/Rust toolchains, browser, or Docker runner. GitHub's file/object APIs can publish source text but cannot execute repository commands or validate a multi-subsystem integration. No UI, runtime, sidecar, CI, or test implementation is represented as complete.

No application source was changed in this handoff. No tests were run. No passing result is claimed.

## Required continuation environment

Open the repository in a local development environment or Codex workspace with the branch checked out. Preserve local changes before syncing.

```bash
git fetch origin
git switch feat/geoai-workspace-platform
git status --short --branch
git log -5 --oneline --decorate
git submodule status
```

If behind remote, fast-forward only after confirming the working tree is clean:

```bash
git pull --ff-only origin feat/geoai-workspace-platform
```

Capture baseline results before implementation:

```bash
uv sync --group dev
uv run pytest
uv run ruff check src tests
cd web
bun install --frozen-lockfile
bun run check
bun test
bun run build
```

Record exit codes and output. Do not mark a task complete when a command was not run.

## Required implementation order

1. **API contract and React panels**
   - Read `src/geomindlite/server/routers/analysis.py`, `skills.py`, their schemas, and service modules.
   - Extend the typed gateway client from actual contracts; do not guess endpoint or response shapes.
   - Add Analysis and Skills views, connect them to shared map/layer state, and cover loading, empty, validation, failure, and unavailable-LLM states.
   - Add component tests for real state transitions and API calls.

2. **Shared runtime and security**
   - Implement one runtime interface with independent browser and Tauri adapters.
   - Remove persistent browser storage for the session bearer. Use a short-lived per-launch bootstrap/IPC channel; keep credentials out of URLs, logs, localStorage, and bundles.
   - Verify host/origin validation and authentication against current FastAPI middleware.
   - Keep development Vite proxy behavior separate from production policy.

3. **Tauri v2 and sidecar**
   - Add the Rust shell, least-privilege capabilities/CSP, native folder picker, and managed Python sidecar.
   - Bind only to loopback on an OS-assigned port; use a machine-readable readiness handshake and cryptographically random per-launch token.
   - Bound startup time, detect child exit, terminate on WebView exit, and test graceful/forced shutdown and orphan prevention.
   - Package an onedir PyInstaller build with GDAL/PROJ assets. Verify Linux packaging on a Linux runner; `cargo check` alone is not a runtime test.

4. **Playwright and CI**
   - Pin Playwright and browser installation consistently with the lockfile.
   - Use deterministic local raster fixtures. Start FastAPI and Vite in CI and wait on explicit readiness endpoints.
   - Exercise actual backend analysis and skill workflows end-to-end; mock only the LLM boundary for deterministic drafting.
   - Upload HTML report, traces, screenshots, and backend/frontend logs on failure.
   - Add separate Python, frontend, E2E, and Tauri compile/package jobs. Required suites must not be silently skipped.
   - Run the workflow on GitHub Actions before claiming CI green.

5. **Documentation and delivery**
   - Update user guides only after behavior is implemented and verified.
   - Update OpenSpec task checkboxes only after relevant commands/tests run.
   - Review the full diff, group related files into meaningful Conventional Commits, push without force, and verify remote HEAD and workflow status.

## Local real-data smoke test

After synthetic tests pass, select a small local workspace and raster files with known CRS, transform, NoData, and band metadata. Verify:

- Workspace creation and reopening.
- Layer catalogue and metadata against source files.
- Global and ROI statistics against independently calculated expected values.
- Point and ROI time-series samples.
- NDVI/SAVI/EVI values and NoData behavior.
- Derived layer display, RGB/single-band rendering, and style persistence.
- Skill draft with configured provider, explicit review/approval, save/version, deterministic execution, and run history.
- Restart behavior and workspace persistence.

Live satellite acquisition is a separate smoke test and must not be required by ordinary CI.

## Completion gates

- [ ] Analysis React workflow connected to real API contracts.
- [ ] Skills React workflow connected to real API contracts.
- [ ] Web runtime independently verified without Tauri.
- [ ] Tauri runtime and secure bootstrap verified.
- [ ] Sidecar readiness, crash handling, shutdown, and no-orphan tests pass.
- [ ] Reproducible Linux sidecar/desktop package built and smoke-tested.
- [ ] Backend and frontend test suites pass.
- [ ] Playwright E2E passes in GitHub Actions with artifacts available.
- [ ] Tauri compile/package CI passes.
- [ ] Documentation and OpenSpec reflect verified behavior.
- [ ] Commits, push, remote HEAD, and latest CI status verified.


## Follow-up implementation (2026-12-11)

The React integration was added in commit `bcbdce6777f5ff15158274f4237d313fc000e365`:
- Added Analysis and Skills navigation/views.
- Added typed API methods for layer catalogue, statistics, spectral-index jobs, skill drafting, validation/save, execution and run history.
- The views use the existing asynchronous job API and surface backend errors.

This is source implementation only. TypeScript, Vitest, Vite build, backend tests and browser interaction have **not** been executed in this environment. The feature tasks remain unchecked until CI/local execution confirms them. The current Analysis view intentionally exposes the layer catalogue, multi-layer statistics and NDVI/SAVI/EVI generation; ROI/time-series UI, richer result visualizations and style editing remain follow-up work.


## Follow-up: runtime adapter and Analysis UI (2026-12-11)

Commit `4b8fe2e` added a shared runtime adapter:
- Browser mode defaults to same-origin API requests.
- Desktop mode can receive an injected API base URL and per-launch session token through `window.__GEOMINDLITE_RUNTIME__`.
- API credentials are held in memory only; the previous localStorage persistence was removed.
- Analysis UI now supports ROI statistics, NDVI/SAVI/EVI generation and point/ROI time-series job submission.

Commit `e16aeb6` completed the runtime token override reset and API contracts. The runtime adapter is not yet wired to a Tauri process; no desktop sidecar exists yet. The CI workflow must invoke the package script as `bun run test` (not Bun's built-in `bun test`) so Vitest-specific global stubs are available.


## Verified CI baseline (2026-12-11)

GitHub Actions run [48824464359](https://github.com/Mahdikalantari555/GeoMindLite/actions/runs/48824464359) completed successfully on commit `85612f3`:
- Backend: Ruff passed; pytest **104 passed** (12 warnings from synchronous tests carrying module-level asyncio marks).
- Frontend: TypeScript passed; Vitest passed; Vite production build passed.
- This verifies the synthetic/offline test suite only. It does not verify MPC credentials, real satellite downloads, the packaged Tauri runtime, PyInstaller sidecar assets, or Playwright browser workflows.

CI-discovered backend fixes:
- Corrected XYZ tile inverse-Mercator bounds and the missing logarithm in projected Y.
- Converted masked integer raster arrays to float before filling NoData with NaN.
- Corrected test host headers to satisfy the intentional TrustedHost allowlist and aligned fake tile requests with the synthetic raster footprint.
- Resolved 19 Ruff findings in the existing backend code and imports.
