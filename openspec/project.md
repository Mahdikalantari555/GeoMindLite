# GeoMindLite — Project Context

Data-sovereign remote-sensing agent, rebuilt lean from GeoMind. Chat on the
map: the agent draws ROIs, acquires satellite scenes (Landsat, Sentinel-2,
Sentinel-1, HLS via the GeoDataEngine submodule), ingests documents, and
answers with citations or abstains.

## Technical context

- One Python package `geomindlite` (src layout), uv, Python 3.12.
  One React 19 + MapLibre frontend in `web/` (single-file Vite build).
- SQLite (FTS5 + sqlite-vec) single-writer behind an asyncio lock; WAL.
- Object store: content-addressed by SHA-256 under `<workspace>/objects/`.
- Embeddings: ONNX `Xenova/all-MiniLM-L6-v2` (auto-download, offline after
  cache) + deterministic hashing fallback. Spaces isolated per modality
  (`text.*`).
- LLM: any OpenAI-compatible endpoint via base_url (free remote tiers or
  local llama.cpp/LM Studio servers). Abstention when unconfigured.
- Agent: budgeted plan→tool-call loop; tools are built-ins plus declarative
  plugin manifests (`workspace/tools/*.yaml`); tool output treated as
  untrusted data.
- Gateway: FastAPI at `/api/v1`; jobs (202) + SSE events; error envelope
  `{error:{code,message,detail?}}`; secrets only as env-var names.

## Established conventions

- ruff (line-length 100); pytest with `unit`/`integration` markers; vitest
  for `web/`.
- Spec-driven: every capability change starts as an OpenSpec change
  (proposal → specs → design → tasks) and is validated before apply.
- `vendor/GeoDataEngine` is never modified; our adapter owns the seam.
