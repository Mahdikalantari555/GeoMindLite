# Tasks — add-document-ingest

## 1. Schema migration

- [x] 1.1 `storage/migrations.py` append migration 0002: asset,
      asset_revision (UNIQUE asset_id+hash), segment (+ 3 FTS triggers),
      embedding_record; index on asset(source_path).
- [x] 1.2 Vector table bootstrap: `ensure_vector_table(conn, space_id, dim)`
      — creates `vec_segments` via sqlite-vec when absent (pins dim), errors
      `embedding_space_mismatch` on dim/space mismatch; no-op when vector
      extension unavailable.

## 2. Embeddings

- [x] 2.1 `embeddings/__init__.py` + `hashing_provider.py` (dims=384,
      signed hashing, L2 norm, deterministic).
- [x] 2.2 `onnx_provider.py`: HF cache download (offline-aware), tokenizers
      encode (truncation 256), onnxruntime session (module-level cache),
      mean-pool + L2 norm; `space_id`/`model_id` properties.
- [x] 2.3 `factory.py`: `build_embedder(settings)` → provider by settings
      (onnx→hashing fallback when offline w/o cache); `EmbeddingResult`
      dataclass; checksum helper.
- [x] 2.4 Unit tests: hashing determinism across instances; onnx shape
      (skip when model not cached, offline-safe); space mismatch error;
      checksum reuse.

## 3. Parsing + chunking

- [x] 3.1 `ingest/loaders.py`: registry by extension (.md/.markdown/.txt/
      .py/.ts/.json/.yaml/... text; .pdf pymupdf; .geojson; .shp geopandas;
      .tif/.tiff rasterio metadata) → `list[SegmentDraft]`; unknown →
      `unsupported_format`; corrupt → `parse_failed`; zero-text PDF →
      `parse_failed` with hint.
- [x] 3.2 `ingest/chunkers.py`: `split_markdown` + `chunk_plain`
      (≤1200 chars, 120 overlap, heading-aware for md).
- [x] 3.3 Unit tests: each loader on small fixtures (tmp files), chunker
      windows/overlap, error codes.

## 4. Pipeline + persistence

- [x] 4.1 `ingest/pipeline.py`: hash → object put → find/create asset by
      source_path → revision idempotence → parse → chunk → embed (checksum
      reuse) → single write txn (revision, segments, embeddings, vec rows,
      FTS via triggers); `IngestResult(asset_id, revision_id, digest,
      segments, reused)`.
- [x] 4.2 Asset/segment storage helpers (`ingest/store.py` or storage
      functions) with soft delete + current-revision joins excluding
      deleted assets.
- [x] 4.3 Unit/integration tests: idempotent re-ingest; changed content →
      new revision; deleted-asset re-ingest recovery; concurrent ingests
      serialize (two threads); FTS query hits right after ingest; deleted
      assets excluded from FTS join helper.

## 5. Gateway routes

- [x] 5.1 `server/routers/ingest.py`: POST /api/v1/ingest (202 job kind
      ingest, staged progress: parse→embed→persist).
- [x] 5.2 `server/routers/assets.py`: GET list (ordering, include_deleted),
      GET detail (revisions + counts), DELETE soft delete (404 unknown).
- [x] 5.3 AppState: cached embedder per space (factory + mismatch error
      surfacing), `state.write` pipeline usage; job worker pattern wired to
      progress.
- [x] 5.4 Integration tests: 202 → poll → SSE progress stages; asset list/
      detail/404 envelope; soft delete + re-ingest recovery via API;
      `embedding_space_mismatch` surfaces as 409 envelope.

## 6. Verification

- [x] 6.1 `uv run pytest` green; `uv run ruff check src tests` clean.
- [x] 6.2 Manual: create workspace, ingest `sample/` fixture docs, list
      assets, FTS smoke via sqlite3 CLI; README status table updated.
