# Tasks — add-scene-acquisition

## 1. Migration + ROI registry

- [ ] 1.1 Migration 0004: `roi`, `scene` tables.
- [ ] 1.2 Routers: POST/GET/DELETE /api/v1/rois with geometry validation
      (`invalid_geometry`), newest-first listing.
- [ ] 1.3 Tests: CRUD + invalid geometry envelope.

## 2. Adapter seam

- [ ] 2.1 `scenes/adapter.py`: SceneAdapter protocol, sensor registry
      (6 fetchers), lazy data_engine import, FakeAdapter for tests, error
      mapping with redaction.
- [ ] 2.2 Unit tests: sensor registry mapping, unsupported sensor, fake
      search/download contract, redacted failures.

## 3. Download pipeline

- [ ] 3.1 `scenes/service.py`: download job fn (idempotence check → search
      → fetch → bundle digest → register scene + asset/revision one txn) +
      scene registry queries.
- [ ] 3.2 Routes: POST /data/search (to_thread), POST /data/download (202
      job), GET /data/scenes?roi_id.
- [ ] 3.3 Tests: full job flow with FakeAdapter (progress stages, registry
      rows, asset provenance), idempotent re-download, unsupported sensor
      envelope, registry listing.

## 4. Tiles + basemap

- [ ] 4.1 `scenes/tiler.py`: XYZ window reads, percentile stretch, RGB
      composite, PNG encode, disk cache keyed by digest.
- [ ] 4.2 Routes: GET /data/tiles/{scene_id}/{z}/{x}/{y}.png;
      GET /basemap/{z}/{x}/{y}.png proxy (allowlisted OpenTopoMap, 502 on
      failure).
- [ ] 4.3 Tests: tile generation from a tiny synthetic raster (fixture),
      cache hit second request, RGB composite, basemap failure → 502
      (mocked upstream).

## 5. Verification

- [ ] 5.1 pytest green; ruff clean; README updated.
- [ ] 5.2 Marked-live smoke (`network` marker, skipped by default) proves
      the seam wiring compiles against real fetcher classes.
