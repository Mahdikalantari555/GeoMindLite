# Spec Delta — document-ingest

## Purpose

Turn local files into searchable, citable knowledge: parse, chunk, persist
segments, and register content-identical revisions idempotently — behind a
202 job with observable progress.

## ADDED Requirements

### Requirement: Idempotent revision registration

Ingesting a file SHALL store its bytes as a content-addressed object and
register an `asset_revision` keyed by (asset identity, SHA-256). Ingesting
the SAME content again SHALL return the existing revision without
re-parsing, re-embedding, or duplicating objects. A NEW revision SHALL be
created when the same asset path yields different bytes (content changed).

#### Scenario: First ingest
- **WHEN** a supported file is ingested into a fresh workspace
- **THEN** the object, asset, revision, and segments exist and the job result names the revision and segment count

#### Scenario: Re-ingest identical content
- **WHEN** the same bytes are ingested again (same or moved path)
- **THEN** the returned revision id is unchanged and segment count does not grow

#### Scenario: Changed content same path
- **WHEN** a file at a previously ingested path is modified and re-ingested
- **THEN** a new revision is registered with its own segments and the asset's current revision points at it

### Requirement: Format coverage

Supported formats SHALL be parsed to text segments with locators:
markdown/text/code (UTF-8: heading- and paragraph-aware), PDF (pymupdf,
one segment range per page with page locators), GeoJSON (one segment per
feature with serialized properties), Shapefile (via geopandas, per-feature),
GeoTIFF (one metadata segment: dimensions, band count, dtype, CRS).

#### Scenario: Markdown headings become structure
- **WHEN** a markdown file with headings is ingested
- **THEN** segments carry heading-aware locators and heading text is retained in context

#### Scenario: PDF pages located
- **WHEN** a text PDF is ingested
- **THEN** segments reference page numbers via locators and citation resolution can map back to the page

### Requirement: Parse failures are explicit

Unsupported formats SHALL fail the ingest job with a stable
`unsupported_format` code. Files that fail parsing (corrupt PDF, broken
archive) SHALL fail with `parse_failed` — never silently produce zero
segments.

#### Scenario: Corrupt file fails cleanly
- **WHEN** an unparseable file is submitted
- **THEN** the job fails with code `parse_failed`, nothing is persisted for it, and the error detail carries no file bytes

### Requirement: Segment persistence with full-text readiness

Persisted segments SHALL be recorded with document-relative order, type,
text, and locator metadata, and SHALL be immediately available to FTS5
queries via synchronized indexing (triggers), without a separate indexing
step. Soft-deleting an asset SHALL mark it (never hard-delete in v1);
deleted assets SHALL be excluded from future retrieval joins.

#### Scenario: Segments searchable right after ingest
- **WHEN** an ingest job completes and an FTS query matches a segment's text
- **THEN** the segment is returned without any manual index rebuild

#### Scenario: Soft delete hides asset
- **WHEN** an asset is deleted via the API and the same content is re-ingested at the same path
- **THEN** the asset becomes live again with its existing revision restored as current (re-ingest is the recovery path)

### Requirement: Job-driven ingest with progress

Ingest SHALL run as a background job (202 {job_id}) with staged progress
(parse → embed → persist) visible on the job record and SSE events; the
job result SHALL carry asset id, revision id, digest, and segment count.
Concurrent ingests SHALL serialize on the single writer without corruption.

#### Scenario: Progress observable
- **WHEN** a multi-page PDF ingest runs
- **THEN** job progress increases across stages and SSE carries only id/status/progress/stage

#### Scenario: Two ingests at once
- **WHEN** two files are ingested concurrently
- **THEN** both complete with all their segments present and no partial revisions

### Requirement: Asset inspection API

The gateway SHALL list assets (id, kind, title, current revision, digest,
segment count, deleted state, created timestamps) with stable ordering, and
return a single asset's detail including its revisions. Unknown ids SHALL
404 with the standard envelope.

#### Scenario: List after ingest
- **WHEN** assets are listed after two ingests
- **THEN** both appear with correct counts and newest-first ordering

#### Scenario: Unknown asset
- **WHEN** a client requests a nonexistent asset id
- **THEN** the response is 404 `asset_not_found`
