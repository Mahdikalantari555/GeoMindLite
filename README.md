# GeoMindLite

> A data-sovereign remote-sensing agent: chat on the map, acquire satellite scenes, inspect raster layers, run deterministic geospatial analysis, and build constrained user workflows.

Under construction — spec-driven development in the open. See openspec/ for authoritative specs and AGENTS.md for contributor guidance.

## Stack

- **Python 3.12 / uv:** one package for storage, ingest, retrieval, QA, agent, scenes and FastAPI gateway.
- **React 19 / Bun:** one frontend using MapLibre and Tailwind.
- **GeoDataEngine:** read-only git submodule at vendor/GeoDataEngine.

## Current status

- **Analysis UI:** layer selection, multi-layer statistics, optional ROI statistics, NDVI/SAVI/EVI jobs, point/ROI time-series submission and structured result display.
- **Skills UI:** draft from natural language, inspect/edit the constrained JSON definition, save, execute and view run history.
- **Shared runtime:** same-origin browser API mode plus Tauri-injected desktop API base URL and per-launch bearer token. Tokens remain in memory. MapLibre tile requests use the same runtime origin and attach the token only to gateway API URLs.
- **Desktop foundation:** Tauri 2 Rust shell, dynamic-port Python sidecar, JSON readiness handshake, per-launch token, PyInstaller onedir build and Linux CI compile/smoke coverage.
- **CI:** backend, frontend, mocked Playwright workflows and Linux desktop/sidecar jobs passed on the recorded green run below. Newer runtime and test-cleanup commits are awaiting their own CI result.

| Capability | State |
|---|---|
| Workspace, ingest, retrieval, QA, scene acquisition and agent | Existing implementation |
| Raster analysis and safe Skills backend | Implemented; Python suite runs in CI |
| Analysis and Skills React workflows | Implemented; mocked browser flows pass |
| Browser/Tauri shared API adapter | Implemented; browser production launch not yet verified |
| Tauri shell and packaged sidecar | Initial Linux build + sidecar smoke pass; native GUI/package not yet runtime-verified |
| CI / Playwright | CI green; Playwright currently mocks the gateway |
| Real MPC data validation | Not run in this environment |

## Verified CI evidence

Green run [48830558363](https://github.com/Mahdikalantari555/GeoMindLite/actions/runs/48830558363) on commit 7ce47e5.

- Python: Ruff passed; **105 tests passed**, with 12 pytest marker warnings.
- Frontend: TypeScript, Vitest and Vite production build passed.
- Playwright: Analysis and Skills mocked-gateway browser flows passed.
- Desktop: PyInstaller sidecar built and passed startup/auth smoke; Rust formatting, cargo check and release executable build passed.

Later commits fix desktop map tile routing/authentication and remove the 12 synchronous-test asyncio-marker warnings. Their CI runs are pending; see the execution handoff for the latest SHA and status.

## Remaining work

- Add native workspace folder selection and least-privilege Tauri capabilities.
- Verify sidecar crash detection, shutdown/orphan behavior from the Rust host, and packaged GDAL/PROJ runtime assets.
- Produce and launch a real Linux installer/AppImage; test the native WebView.
- Add deterministic real-backend Playwright coverage for Analysis and Skills.
- Finish Analysis style editing, time-series visualization and export.
- Run a separately labelled smoke test against user-provided local data / MPC archive.
- Complete security review of production local-browser bootstrap and launch lifecycle.

## Development

See AGENTS.md for canonical uv/Bun commands and the OpenSpec workflow.