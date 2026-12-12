# GeoMindLite

> A data-sovereign remote-sensing agent: chat on the map, acquire satellite scenes, inspect raster layers, run deterministic geospatial analysis, and build constrained user workflows.

Under construction — spec-driven development in the open. See `openspec/` for authoritative specs and `AGENTS.md` for contributor guidance.

## First launch

GeoMindLite creates a persistent **Default Project** automatically in `~/.geomindlite/default-project`. You can start chatting, acquiring data and running GIS operations immediately; creating or selecting a Project is not a prerequisite.

Set `GEOMINDLITE_PROJECT` to use a different Project directory. Existing installations using `GEOMINDLITE_WORKSPACE` continue to work; the legacy variable is used when the new one is unset.

## Stack

- **Python 3.12 / uv:** storage, ingest, retrieval, QA, Agent runtime, scenes and FastAPI gateway.
- **React 19 / Bun:** MapLibre Project panel, Vercel AI SDK UI stream adapter and Tailwind.
- **GeoDataEngine:** read-only git submodule at `vendor/GeoDataEngine`.

## Current status

- **Default Project:** automatically initialized and persisted; no manual setup is required. Legacy workspace-path configuration remains supported.
- **Agent runtime:** durable SQLite-backed runs/jobs, ordered event persistence and replay, disconnect-safe submission, backend cancellation and linked child-job cancellation. Raster workers check cancellation between block operations.
- **Agent UX:** lifecycle states, per-message Activity Timeline, elapsed time and backend-derived child-job progress. No fabricated ETA or private chain-of-thought is displayed.
- **Operation approvals:** scene downloads, ROI creation, raster-index generation, layer-style changes and document ingestion wait for explicit approval. Approval summaries are sanitized; pending approvals expire when their Agent run is interrupted on restart.
- **Teach Agent:** approved Memory has proposal/approve/reject/edit/disable/delete flows and is supplied as untrusted reference context. Skills use a visual declarative workflow editor, server validation, explicit approve-and-save, execution and run history.
- **Project panel:** responsive Project/Map/Agent surfaces; desktop panels resize, collapse and restore persisted layout preferences. The Layer Manager supports visibility, ordering, rename, removal, zoom-to, metadata and persistent single-band and RGB raster styling.
- **Acquisition:** selectable AOI, sensor/date controls, result preview and an effective-query summary. Cloud-cover filtering is currently a client-side preview filter; AOI, sensor and dates are sent to the catalog search.
- **Streaming:** the FastAPI adapter emits Vercel AI SDK UI message/data parts, provider text deltas and live tool/job events. Tool-call arguments are assembled from streaming deltas; providers that reject or ignore SSE fall back to a normal completion.
- **Desktop foundation:** existing Tauri 2 Rust shell, native project-folder picker, dynamic-port Python sidecar and packaging workflows remain separate from this UX change.

| Capability | State |
|---|---|
| Default Project initialization and legacy path compatibility | Implemented; startup tests added |
| Durable Agent runs, event replay and cancellation | Implemented; backend integration tests pass |
| SDK UI adapter, lifecycle and Activity Timeline | Implemented; browser tests pass |
| Operation approvals and Teach Agent Memory | Implemented; approval paths covered by backend and browser tests |
| Visual Skill authoring and explicit validation/approval | Implemented; browser test passes |
| Responsive, resizable, collapsible Project panel | Implemented; layout persistence tested |
| Layer Manager and acquisition AOI workflow | Implemented for current raster/catalog APIs |
| Vector symbology | Not implemented; current layer model is raster-only |

## Verified CI evidence

Latest Project-first validation: [run 48966565331](https://github.com/Mahdikalantari555/GeoMindLite/actions/runs/48966565331).

- Python/Ruff: **137 tests passed**; lint passed.
- Frontend: TypeScript, **11 Vitest tests**, and production build passed.
- Playwright: **11 browser tests passed** (10 mocked-gateway scenarios plus one real FastAPI / deterministic mock-LLM scenario), including Project panel collapse/restore.
- OpenSpec strict validation passed.
- Base-branch regression baseline against PR base SHA `87bd6fcc`: Ruff + **107 Python tests**, TypeScript + **11 Vitest tests**, and production build passed in [run 48966368053](https://github.com/Mahdikalantari555/GeoMindLite/actions/runs/48966368053).
- Desktop sidecar/Tauri compile was skipped because this change does not modify desktop code.

## Validation ownership

Live MPC archive and user-local-data validation will be performed by the user on their own machine. Remote CI uses isolated test Projects and deterministic fixtures; it does not claim to validate the user's real archive or raster data. Native Tauri window/folder-dialog interaction, installed-package launch and Fedora AppImage runtime verification remain separate desktop tasks.

## Development

See `AGENTS.md` for canonical uv/Bun commands and the OpenSpec workflow.
