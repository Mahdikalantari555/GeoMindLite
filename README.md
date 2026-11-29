# GeoMindLite

> The integrated, lean rebuild of [GeoMind](https://github.com/Mahdikalantari555/GeoMind):
> a data-sovereign remote-sensing agent. Chat on the map — the agent draws ROIs,
> finds and downloads satellite scenes, reads your documents, and answers with
> citations or it abstains. Free stack: keyless Planetary Computer data, local
> ONNX embedder, any OpenAI-compatible LLM (remote free tier or local server).

Under construction — spec-driven development in the open, one OpenSpec change at a time.
See `openspec/` for the authoritative specs and `AGENTS.md` for agent guidance.

## Stack

- **One Python package** (`geomindlite`, uv-managed, Python 3.12): storage, ingest,
  retrieval, QA, agent, scene acquisition, FastAPI gateway.
- **One frontend** (`web/`): React 19 + MapLibre + Tailwind 4, single-file build.
- **Scene engine**: [GeoDataEngine](https://github.com/Mahdikalantari555/GeoDataEngine)
  as a git submodule (`vendor/GeoDataEngine`) — consumed as-is, never edited.

## Status

| Capability | Change | State |
|---|---|---|
| Workspace + storage | `bootstrap-workspace-storage` | **done** |
| Document ingest | `add-document-ingest` | **done** |
| Hybrid search + cited QA | `add-hybrid-search-qa` | **done** |
| Scene acquisition | `add-scene-acquisition` | **done** |
| Agent chat + plugins | `add-agent-chat-tools` | **done** |
| Studio frontend | `add-studio-frontend` | planned |
| Hardening + benchmark | `harden-and-polish` | planned |
