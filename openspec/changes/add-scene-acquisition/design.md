# Design — add-scene-acquisition

## Context

vendor/GeoDataEngine `data_engine.io` exports Landsat/Sentinel-2/Sentinel-1
(GRD+RTC)/HLS fetchers: `search_scenes(roi_geometry, date_range)` (metadata
only) and `fetch_scenes(roi_geometry, date_range, output_dir, ...)`
(downloads, returns scene dicts with file paths). Upstream defects to
respect (never fix in-submodule): undeclared deps already added on our side
(pystac-client, matplotlib); min_coverage_ratio default 1 in fetch vs 0.9
historical — we pass ours explicitly.

## Goals / Non-Goals

**Goals:** acquisition works end-to-end with fake-based tests; browser is
gateway-only. **Non-Goals:** preview thumbnails, COG rewrite, S1 UI
polarization pickers (see proposal).

## Decisions

1. **Adapter seam**: `scenes/adapter.py` defines `SceneAdapter` protocol +
   `build_adapter(sensor, cache_dir)`; data_engine imported lazily INSIDE
   the factory (matplotlib import cost kept out of gateway boot). Errors:
   map upstream `NoSceneFoundError/PartialDataError/DownloadError` → our
   codes; anything else → `search_failed`/`download_failed` with log-only
   detail.
2. **Digest for a scene bundle**: sha256 over sorted "filename:filesha256"
   lines — content identity without duplicating gigabytes into objects/
   (documented deviation: scene files stay in `scenes/`, digest recorded on
   the asset_revision; ingest-side small files still go through objects/).
3. **Tiles** (`scenes/tiler.py`): XYZ → rasterio window via the band file's
   transform; per-band 2/98 percentile stretch (computed on the intersecting
   window); RGB composite stacks 3 stretched bands; PNG encoded via Pillow.
   Disk cache `<workspace>/cache/tiles/<digest12>/<z>-<x>-<y>-<bands>.png`
   keyed by the scene digest (stable across file moves).
4. **Basemap proxy**: httpx GET to OpenTopoMap with a descriptive User-Agent,
   10s timeout, pass-through bytes with short cache headers; failures → 502
   envelope. Single upstream allowlisted (no user-supplied URLs — SSRF-safe).
5. **ROI geometry**: store exactly the submitted GeoJSON dict; validate via
   shapely `shape()` + `is_empty`/type check (shapely already a dep).
   Bounds-derived search is the adapter's job (it normalizes geometry).
6. **Jobs**: download job fn: check idempotence → adapter.search (for the
   one scene id) → adapter.fetch (selected_ids=[scene_id]) → digest →
   register asset/revision/scene in one write txn → overviews post-step
   (rasterio build_overviews, best-effort, failure = warning only).

## Risks / Trade-offs

- [Live network in dev only] → integration tests use FakeAdapter; a marked
  `network` smoke test exists but is skipped by default.
- [Tile percentile per-request on huge windows] → cache + z-level windows
  keep windows small; acceptable v1.
- [OpenTopoMap rate limits] → Cache-Control headers set; single allowlisted
  upstream; acceptable for single-user local product.

## Migration Plan

Migration 0004 appended (roi, scene tables). No data migration.

## Open Questions

None.
