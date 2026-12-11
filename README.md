# GeoMindLite

> The integrated, lean rebuild of [GeoMind](https://github.com/Mahdikalantari555/GeoMind): a data-sovereign remote-sensing agent. Chat on the map — the agent draws ROIs, finds and downloads satellite scenes, reads your documents, and answers with citations or it abstains. Free stack: keyless Planetary Computer data, local ONNX embedder, any OpenAI-compatible LLM (remote free tier or local server).

Under construction — spec-driven development in the open, one OpenSpec change at a time. See `openspec/` for the authoritative specs and `AGENTS.md` for agent guidance.

## Stack

- **One Python package** (`geomindlite`, uv-managed, Python 3.12): storage, ingest, retrieval, QA, agent, scene acquisition, FastAPI gateway.
- **One frontend** (`web/`): React 19 + MapLibre + Tailwind 4, single-file build.
- **Scene engine**: [GeoDataEngine](https://github.com/Mahdikalantari555/GeoDataEngine) as a git submodule (`vendor/GeoDataEngine`) — consumed as-is, never edited.

## Status

- Analysis and Skills React views are connected to the `/api/v1` backend. Initial frontend typecheck, unit tests and production build are passing in GitHub Actions.\n- A shared runtime adapter now supports same-origin browser mode and injected desktop API endpoint/session credentials; credentials are memory-only. Tauri shell and packaged sidecar remain pending.


| Capability | Change | State |
|---|---|---|
| Workspace + storage | `bootstrap-workspace-storage` | **done** |
| Document ingest | `add-document-ingest` | **done** |
| Hybrid search + cited QA | `add-hybrid-search-qa` | **done** |
| Scene acquisition | `add-scene-acquisition` | **done** |
| Agent chat + plugins | `add-agent-chat-tools` | **done** |
| Raster analysis and safe Skills backend | `51b4a4b` | implemented; test execution not independently verified in this handoff |
| Initial analysis/Skills backend tests | `a321408` | committed; test execution not independently verified in this handoff |
| Analysis and Skills React workflows | `build-geoai-workspace` | implemented; CI verification in progress |
| Shared runtime adapter | `build-geoai-workspace` | implemented; Tauri bootstrap integration pending |\n| Tauri shell and packaged Python sidecar | `build-geoai-workspace` | pending |
| GitHub Actions CI | `build-geoai-workspace` | active; backend and frontend checks configured |\n| Playwright E2E | `build-geoai-workspace` | pending |

## Execution handoff

The remaining Web, Desktop, Playwright, and CI work requires an executable repository checkout. See [the execution handoff](docs/EXECUTION-HANDOFF-WEB-DESKTOP-CI.md) for verified repository findings, exact setup/check commands, implementation order, blockers, and completion gates.

## Development

See `AGENTS.md` for canonical local development commands and the OpenSpec workflow.
