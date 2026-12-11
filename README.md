# GeoMindLite

> A data-sovereign remote-sensing agent: chat on the map, acquire satellite scenes, inspect raster layers, run deterministic geospatial analysis, and build constrained user workflows.

Under construction — spec-driven development in the open. See openspec/ for authoritative specs and AGENTS.md for contributor guidance.

## Stack

- **Python 3.12 / uv:** one package for storage, ingest, retrieval, QA, agent, scenes and FastAPI gateway.
- **React 19 / Bun:** one frontend using MapLibre and Tailwind.
- **GeoDataEngine:** read-only git submodule at vendor/GeoDataEngine.

## Current status

- **Analysis UI:** layer selection, multi-layer statistics, optional ROI statistics, NDVI/SAVI/EVI jobs, point/ROI time-series extraction, per-band chart and CSV export.
- **Skills UI:** draft from natural language, inspect/edit the constrained JSON definition, save, execute and view run history.
- **Shared runtime:** same-origin browser API mode plus Tauri-injected desktop API base URL and per-launch bearer token. Tokens remain in memory. MapLibre tile requests use the same runtime origin and attach the token only to gateway API URLs.
- **Desktop foundation:** Tauri 2 Rust shell, native workspace folder picker, dynamic-port Python sidecar, JSON readiness handshake, per-launch token and PyInstaller onedir build.
- **CI:** backend, frontend, mocked Playwright, sidecar smoke, Rust checks and Debian and Fedora-compatible AppImage package assembly run in GitHub Actions. Playwright remains gateway-mocked; native GUI launch and live MPC are not claimed.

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

Verified run [48845106366](https://github.com/Mahdikalantari555/GeoMindLite/actions/runs/48845106366):

- Python: Ruff passed; **107 tests passed**.
- Frontend: TypeScript, Vitest and Vite production build passed.
- Playwright: **2 mocked-gateway browser tests passed** (Analysis and Skills workflows).
- Desktop: PyInstaller sidecar build and startup/auth smoke passed; Rust formatting, cargo check and lifecycle tests passed.
- The Debian package build produced its .deb before the combined AppImage step failed; package inspection/upload were skipped in that run.
- A Debian-only package build and inspection workflow has now been pushed; its CI run is pending.
- Native Tauri window/folder-dialog interaction, installed-package launch, real MPC data and full real-backend Playwright are not verified here.
- AppImage packaging is enabled with linuxdeploy extract-and-run mode; verify the latest CI artifact before installation.

## Remaining work

- Verify the Debian-only package build and inspect its contents in the latest CI run.
- Launch and interact with the Debian package on a desktop-capable Linux host; verify native folder dialog and packaged GDAL/PROJ runtime assets.
- Verify the Fedora AppImage artifact on Fedora, including first launch and WebKitGTK runtime dependencies.
- Complete secure local-browser production bootstrap and authentication lifecycle.
- Finish Analysis symbology/style editor; chart and CSV export are implemented.
- Add Playwright coverage against the real FastAPI backend (mock only the LLM boundary).
- Run a separately labelled smoke test against user-provided local data / MPC archive.
## Development

See AGENTS.md for canonical uv/Bun commands and the OpenSpec workflow.