# Design — add-document-ingest

## Context

Change 1 delivered `Database` (single writer, atomic migrations), `ObjectStore`
(SHA-256), strict settings, jobs + SSE. GeoMind references:
`libs/geomemory/src/geomemory/storage/schema.sql` (asset/revision/segment/
embedding_record + FTS triggers — port verbatim where possible),
`ingest/pipeline.py`, `embeddings/{provider,hashing_text,text_embedder}.py`.

## Goals / Non-Goals

**Goals:** provenance chain asset→revision→segment→embedding lands once,
correctly; ingest idempotent; retrieval-ready (FTS triggers + vec table).
**Non-Goals:** vision embeddings, OCR, table extraction, collections,
entities/relations, reindex CLI (reindex = delete + re-ingest in v1).

## Decisions

1. **No collections layer.** GeoMind requires every asset to sit in a
   collection; Lite v1 has exactly one implicit scope. A later migration can
   add `collection_id` without breaking anything. Fewer joins, fewer tables.
2. **Schema**: `asset` (kind: document|code|raster|vector|table, title,
   current_revision_id, deleted_at), `asset_revision` (UNIQUE(asset_id,
   hash), parser_version), `segment` (revision_id, segment_type, text,
   locator JSON, seq) + the three FTS sync triggers ported verbatim,
   `embedding_record` (segment_id, space_id PK, model, dim, checksum,
   vector BLOB). `vec_segments` = sqlite-vec `vec0(embedding float[384])`,
   rowid = embedding_record.rowid; KNN then join to `embedding_record` for
   space filtering. Dimension pinned on first `CREATE VIRTUAL TABLE`;
   creating a second vec table for a different dim = `embedding_space_mismatch`.
3. **Parser registry**: extension → loader function returning
   `list[SegmentDraft(text, locator, type)]`. Loaders are pure functions
   (bytes/path → drafts) so tests need no mocking. PDF: pymupdf per page;
   GeoJSON: json.load → feature properties JSON; Shapefile: geopandas read
   → per-feature properties (+ WKT in metadata); GeoTIFF: rasterio profile
   summary. parser_version strings gate future re-parse policies.
4. **Chunking**: `split_markdown` (headings → sections; long sections
   paragraph-merged into ≤1200-char windows, 120 overlap) and
   `chunk_plain` (blank-line paragraphs merged the same way). No token
   counting in v1 (chars are a fine proxy for MiniLM's 256-token window at
   this scale).
5. **Embeddings**: `embeddings/onnx_provider.py` — HF hub download to local
   cache dir (honors offline flag), tokenizers for encoding, onnxruntime
   session (intra-op threads = cpu), mean pooling + L2 norm. Session cached
   per (model, cache_dir) module-level to avoid per-call reloads (GeoMind
   P-072 lesson). `hashing_provider.py` — 3 signed feature-hashing dims=384,
   deterministic. space_id from provider; factory `build_embedder(settings)`
   returns (provider, space_id). Checksum = sha256(text)[:16] for reuse.
6. **Ingest pipeline** (`ingest/pipeline.py`): `ingest_file(workspace,
   path, embedder, on_progress) -> IngestResult` —
   hash→object put→find-or-create asset (by stable asset key = relative
   path within ingest roots? NO — asset identity = content path: use
   `source_path` on asset; changed bytes → new revision)→ if
   revision exists: idempotent return → parse→chunk→embed (checksum
   reuse)→single `workspace.db.write` transaction persisting revision +
   segments + embeddings + vec rows.
7. **Asset identity**: asset = source_path (unique index); re-ingest at
   same path with same hash → existing current revision; different hash →
   new revision, old segments orphaned (stay with old revision, excluded
   from retrieval via current_revision_id join). Same bytes at a NEW path →
   dedupe note: object already exists; asset created with its own revision
   pointing at the same digest — allowed (objects are content-addressed,
   assets are path-scoped).
8. **Routes**: `POST /ingest {path}` → 202 job kind=ingest; worker calls
   pipeline via state.write-coupled helpers in to_thread, on_progress →
   handle.set_progress. `GET /assets` (newest first, `include_deleted`
   flag), `GET /assets/{id}`, `DELETE /assets/{id}` → soft delete.
9. **geopandas** added to OUR deps (shapefile loader); rasterio already
   present via GeoDataEngine — declare explicitly since ingest imports it
   directly.

## Risks / Trade-offs

- [vec0 dimension pinned at first table creation; model switch needs manual
  reindex] → explicit `embedding_space_mismatch` error + documented reindex
  recipe (delete DB embeddings → re-ingest). Acceptable for v1.
- [geopandas import weight] → lazy import inside the shapefile loader only.
- [pymupdf AGPL] → documented in AGENTS.md; local-only use.
- [no OCR → scanned PDFs yield empty segments] → parse_failed if zero
  text extracted, with a clear message pointing at future OCR change.

## Migration Plan

Migration 0002 appended (never edited); fresh workspaces get it on create,
existing on open. No data migration needed (first data-bearing change).

## Open Questions

None. Vision granularity decisions were already made for GeoMind (ADR 0003)
and are out of v1 scope here.
