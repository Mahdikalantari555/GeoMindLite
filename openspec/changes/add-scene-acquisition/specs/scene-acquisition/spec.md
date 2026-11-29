# Spec Delta — scene-acquisition

## Purpose

ROI registry and satellite scene acquisition over the GeoDataEngine seam:
search what flew over an ROI, download it as a background job, register it
with provenance, and serve map tiles from it.

## ADDED Requirements

### Requirement: ROI registry

Users SHALL create, list, and delete ROIs: a name plus a GeoJSON polygon
geometry (lon/lat). Creation SHALL validate the geometry is a non-empty
polygon; listing SHALL return creations newest-first; deletion SHALL
remove the ROI (scenes acquired for it remain registered).

#### Scenario: Create and list an ROI
- **WHEN** a valid polygon ROI is created
- **THEN** it appears in the list with its geometry intact

#### Scenario: Invalid geometry rejected
- **WHEN** a ROI is created with a non-polygon or empty geometry
- **THEN** the request fails with `invalid_geometry`

### Requirement: Scene search over the adapter seam

Scene search SHALL delegate to the acquisition adapter for the requested
sensor (landsat, sentinel-2, sentinel-1, sentinel-1-rtc, hls-l30,
hls-s30) with an ROI polygon and inclusive date range, returning
per-scene metadata (scene id, date, cloud cover when available, sensor).
Results SHALL be sync (seconds-scale) and dispatched off the event loop.
Unsupported sensors SHALL fail with `unsupported_sensor`; upstream
no-scene results SHALL surface as an empty list, upstream failures as
`search_failed` (detail redacted).

#### Scenario: Search returns scenes
- **WHEN** a search runs over an ROI with imagery in range
- **THEN** scene metadata is returned ordered by date with sensor tags

#### Scenario: Adapter failure is redacted
- **WHEN** the upstream adapter raises
- **THEN** the client receives `search_failed` without raw upstream exception text

### Requirement: Download jobs with provenance

Scene download SHALL run as a 202 background job (search → download →
register) with staged progress over SSE. Downloaded files land under
`<workspace>/scenes/`. Successful registration SHALL create a scene row
(sensor, scene id, date, cloud cover, directory, content digest computed
over the band files) and a raster asset/revision so the provenance chain
covers acquired imagery. Re-downloading the same scene+ROI SHALL be
idempotent: the existing registration is returned (no re-download).

#### Scenario: Download completes and registers
- **WHEN** a download job succeeds
- **THEN** the scene appears in the registry with a digest and an asset revision

#### Scenario: Idempotent re-download
- **WHEN** the same scene is downloaded again for the same ROI
- **THEN** the job succeeds returning the existing registration without downloading again

### Requirement: Tile serving with cache

The gateway SHALL serve XYZ PNG tiles from registered scenes: a single
band or an RGB composite, contrast-stretched per band by the 2/98
percentile of the intersecting window. Tiles SHALL be cached on disk keyed
by scene, z/x/y, and band selection; scene files unchanged ⇒ cache hit.
Out-of-range tiles SHALL return transparent-empty images rather than
errors.

#### Scenario: RGB composite renders
- **WHEN** a tile is requested with three registered band names
- **THEN** a color-composited PNG is returned, and a second identical request is served from cache

### Requirement: Basemap proxy

The gateway SHALL proxy an OpenTopoMap basemap at `/basemap/{z}/{x}/{y}`,
so the browser never contacts third-party tile servers directly.
Upstream failures SHALL return 502 `basemap_unavailable` with short-lived
cache headers instead of error pages.

#### Scenario: Browser stays gateway-only
- **WHEN** the frontend requests basemap tiles
- **THEN** all tile traffic flows through the gateway origin
