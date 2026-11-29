# Proposal — add-document-ingest

## Why

The workspace can store objects but has no knowledge yet. Ingest turns local
files into the provenance chain the whole product rests on
(`asset → asset_revision → segment → embedding`), making content searchable
and citable in change 3. GeoMind's hardened schema (FTS5 triggers, revision
dedupe, space-scoped embeddings) is ported slimmed — no collections, no
entity/relation/graph subsystems.

## What Changes

- Migration 0002: `asset`, `asset_revision`, `segment` (+ FTS5 sync
  triggers), `embedding_record`; sqlite-vec virtual table `vec_segments`
  created when the vector extension is available (dimension pinned at first
  index build, from the embedding model).
- Ingest pipeline: file → SHA-256 → object store → parse → chunk → persist
  segments → embed → vector insert, all in one write transaction; re-ingesting
  identical content is an idempotent no-op (same revision returned).
- Loaders: markdown/text/code (UTF-8), PDF (pymupdf text per page),
  GeoJSON (per-feature property segments), Shapefile (via geopandas,
  per-feature), GeoTIFF (metadata segment via rasterio; pixels are NOT
  embedded in v1).
- Chunkers: heading-aware splitting for markdown; paragraph-merge with
  bounded char windows + overlap for plain text.
- Text embeddings: ONNX provider (`Xenova/all-MiniLM-L6-v2`, auto-download,
  offline once cached) + deterministic hashing fallback (zero-network,
  test mode); `space_id` isolates embedding spaces; provider/dimension
  mismatch fails with `embedding_space_mismatch` instead of cross-space
  pollution (GeoMind audit M-057).
- Gateway routes: `POST /api/v1/ingest` (202 job, kind=ingest, staged
  progress over SSE), `GET /api/v1/assets`, `GET /api/v1/assets/{id}`,
  `DELETE /api/v1/assets/{id}` (soft delete; retrieval in change 3 must
  filter it — GeoMind audit M-051 lesson).

## Capabilities

### New Capabilities

- `document-ingest`: format handling, chunking, idempotent revisions,
  soft delete, job-driven ingest with progress.
- `text-embeddings`: embedding providers, space identity, offline/degraded
  behavior, dimension pinning.

### Modified Capabilities

(none — new capabilities only)

## Impact

- Code: `src/geomindlite/ingest/`, `src/geomindlite/embeddings/`, new
  storage migration, routers `ingest.py` + `assets.py`, AppState gains
  embedder factory. `pyproject.toml` adds `geopandas` (shapefile loader).
- API: +4 routes under /api/v1.
- Non-goals: OCR/scanned PDFs, table extraction, vision embeddings,
  collections, multi-format re-parse policies, thumbnailing.

## Non-goals

(folded into Impact above; no API/dependency changes beyond those listed)
