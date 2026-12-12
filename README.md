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
- **Streaming limitation:** the FastAPI adapter emits Vercel AI SDK UI message/data parts and live tool/job events. Final model text is currently delivered as a completed text chunk rather than provider-token streaming.
- **Desktop foundation:** existing Tauri 2 Rust shell, native workspace folder picker, dynamic-port Python sidecar and packaging workflows remain separate from this UX change.

| Capability | State |
|---|---|
| Durable Agent runs, event replay and cancellation | Implemented; backend integration tests pass |
| SDK UI adapter, lifecycle and Activity Timeline | Implemented; browser tests pass |
| Operation approvals and Teach Agent Memory | Implemented; approval paths covered by backend and browser tests |
| Visual Skill authoring and explicit validation/approval | Implemented; browser test passes |
| Responsive, resizable, collapsible workspace | Implemented; layout persistence tested |
| Layer Manager and acquisition AOI workflow | Implemented for current raster/catalog APIs |
| Vector symbology and provider-token text streaming | Not implemented |
| Real MPC archive validation and real-backend Playwright | Not run |

## Verified CI evidence

Verified run [48957030064](https://github.com/Mahdikalantari555/GeoMindLite/actions/runs/48957030064) on the workspace feature PR:

- Python/Ruff: **125 tests passed**; lint passed.
- Frontend: TypeScript, **11 Vitest tests**, and production build passed.
- Playwright: **6 mocked-gateway browser tests passed**, covering acquisition AOI, Skill validation/approval, Memory approval, operation approval, Agent timeline/progress and persistent panel layout.
- Desktop sidecar/Tauri compile was skipped because this change does not modify desktop code.
- Tests use a mocked gateway; they do not establish native GUI launch, installed-package behavior or live MPC archive correctness.

## Remaining work

- Add provider-token incremental text streaming while keeping tool-call reasoning private.
- Add Playwright coverage for browser refresh/replay and Stop/cancellation; backend integration tests currently cover those paths.
- Vector symbology is not exposed because the current layer model is raster-only; RGB band assignment and single-band stretch/palette controls use the existing raster style contract.
- Add real-FastAPI browser tests (mock only the LLM boundary) and run a separately labelled smoke test against user-provided local data / MPC archive.
- Run OpenSpec CLI validation and local baseline checks in a local checkout; they were not run in this remote editing environment.
- Native Tauri window/folder-dialog interaction, installed-package launch and Fedora AppImage runtime verification remain separate desktop tasks.

## Development

See `AGENTS.md` for canonical uv/Bun commands and the OpenSpec workflow.
