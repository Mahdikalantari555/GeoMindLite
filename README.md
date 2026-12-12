# GeoMindLite

> A data-sovereign remote-sensing agent: chat on the map, acquire satellite scenes, inspect raster layers, run deterministic geospatial analysis, and build constrained user workflows.

Under construction — spec-driven development in the open. See `openspec/` for authoritative specs and `AGENTS.md` for contributor guidance.

## Stack

- **Python 3.12 / uv:** storage, ingest, retrieval, QA, Agent runtime, scenes and FastAPI gateway.
- **React 19 / Bun:** MapLibre workspace, Vercel AI SDK UI stream adapter and Tailwind.
- **GeoDataEngine:** read-only git submodule at `vendor/GeoDataEngine`.

## Current status

- **Agent runtime:** durable SQLite-backed runs/jobs, ordered event persistence and replay, disconnect-safe submission, backend cancellation and linked child-job cancellation. Raster workers check cancellation between block operations.
- **Agent UX:** lifecycle states, per-message Activity Timeline, elapsed time and backend-derived child-job progress. No fabricated ETA or private chain-of-thought is displayed.
- **Operation approvals:** scene downloads, ROI creation, raster-index generation, layer-style changes and document ingestion wait for explicit approval. Approval summaries are sanitized; pending approvals expire when their Agent run is interrupted on restart.
- **Teach Agent:** approved Memory has proposal/approve/reject/edit/disable/delete flows and is supplied as untrusted reference context. Skills use a visual declarative workflow editor, server validation, explicit approve-and-save, execution and run history.
- **Workspace:** responsive Workspace/Map/Agent surfaces; desktop panels resize, collapse and restore persisted layout preferences. The Layer Manager supports visibility, ordering, rename, removal, zoom-to, metadata and persistent single-band and RGB raster styling.
- **Acquisition:** selectable AOI, sensor/date controls, result preview and an effective-query summary. Cloud-cover filtering is currently a client-side preview filter; AOI, sensor and dates are sent to the catalog search.
- **Streaming:** the FastAPI adapter emits Vercel AI SDK UI message/data parts, provider text deltas and live tool/job events. Tool-call arguments are assembled from streaming deltas; providers that reject or ignore SSE fall back to a normal completion.
- **Desktop foundation:** existing Tauri 2 Rust shell, native workspace folder picker, dynamic-port Python sidecar and packaging workflows remain separate from this UX change.

| Capability | State |
|---|---|
| Durable Agent runs, event replay and cancellation | Implemented; backend integration tests pass |
| SDK UI adapter, lifecycle and Activity Timeline | Implemented; browser tests pass |
| Operation approvals and Teach Agent Memory | Implemented; approval paths covered by backend and browser tests |
| Visual Skill authoring and explicit validation/approval | Implemented; browser test passes |
| Responsive, resizable, collapsible workspace | Implemented; layout persistence tested |
| Layer Manager and acquisition AOI workflow | Implemented for current raster/catalog APIs |
| Vector symbology | Not implemented; current layer model is raster-only |
| Real MPC archive validation | Not run; no live archive/data access in this environment |

## Verified CI evidence

Verified PR run [48964958020](https://github.com/Mahdikalantari555/GeoMindLite/actions/runs/48964958020) on the workspace feature PR:

- Python/Ruff: **132 tests passed**; lint passed.
- Frontend: TypeScript, **11 Vitest tests**, and production build passed.
- Playwright: **11 browser tests** (10 mocked-gateway scenarios plus one real FastAPI test using a deterministic mock LLM), covering refresh/replay, backend cancellation, streamed provider text, RGB styling, Skills and Memory approvals.
- OpenSpec: `openspec validate redesign-geoai-workspace-ux --strict` passed.
- Base-branch baseline (PR base SHA `87bd6fcc`): Ruff and **107 Python tests** passed; TypeScript, **11 Vitest tests**, and production build passed.
- Desktop sidecar/Tauri compile was skipped because this change does not modify desktop code.
- The real-backend test uses an empty workspace and deterministic mock LLM; it does not establish live MPC archive correctness or real-data raster behavior.

## Remaining work

- Live MPC archive / user-local-data smoke validation is **NOT RUN**: the archive and user workspace data are not available to this remote session. The real-FastAPI browser test uses an isolated empty workspace and deterministic mock LLM; it does not validate live catalog access or real raster data.
- A direct local clone is also **BLOCKED** in this environment because `github.com` DNS resolution fails; all repository checks above ran on GitHub Actions.
- Vector symbology is intentionally unsupported by the current raster-only layer model. Desktop packaging remains out of scope for this UX change.
- Native Tauri window/folder-dialog interaction, installed-package launch and Fedora AppImage runtime verification remain separate desktop tasks.

## Development

See `AGENTS.md` for canonical uv/Bun commands and the OpenSpec workflow.
