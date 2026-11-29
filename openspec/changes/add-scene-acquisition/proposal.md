# Proposal — add-scene-acquisition

## Why

The map product needs satellite data: draw an ROI, search what flew over it,
download it, render it. GeoDataEngine (the submodule) owns acquisition —
this change wraps it behind our gateway contract with jobs, provenance, and
tile serving, WITHOUT editing the submodule (AGENTS.md invariant 8).

## What Changes

- Migration 0004: `roi` (named GeoJSON geometries) and `scene`
  (acquired scene registry: sensor, date, cloud cover, directory,
  content digest) tables; acquired scenes register as raster assets for the
  provenance chain.
- `scenes/adapter.py` — the ONLY module importing `data_engine`: sensor →
  fetcher factory (landsat, sentinel-2, sentinel-1 GRD/RTC, HLS L30/S30),
  GeoDataEngine facade calls, stable error mapping (`no_scenes`,
  `partial_data`, `download_failed`). Tests use a FakeAdapter; no test
  touches the network.
- Routes: `POST /rois` + `GET /rois` + `DELETE /rois/{id}`;
  `POST /data/search` (sync, threadpool — STAC query is seconds);
  `POST /data/download` (202 job, staged progress: search→download→
  register); `GET /data/scenes?roi_id`; `GET /data/tiles/{scene_id}/
  {z}/{x}/{y}.png?bands=…` (percentile-stretched single-band or RGB
  composite, disk-cached — audit G-033 lesson);
  `GET /basemap/{z}/{x}/{y}.png` (gateway-proxied OpenTopoMap, so the
  browser never contacts third parties directly).
- Downloads land in `<workspace>/scenes/<sensor>_<date>_<short-id>/`;
  rasterio overviews built post-download for fast tile reads.

## Capabilities

### New Capabilities

- `scene-acquisition`: ROI registry, sensor-agnostic search/download over
  the GeoDataEngine seam, scene registry with provenance, tile serving,
  basemap proxy.

### Modified Capabilities

(none)

## Impact

- Code: `src/geomindlite/scenes/`, routers `rois.py`, `data.py`, migration
  0004; `pyproject.toml` adds `pillow` (PNG tile encoding).
- Dependencies on network: only live gateway use (never tests).

## Non-goals

- No Sentinel-1 specific UI polarization pickers, no on-the-fly reproj,
  no scene preview thumbnails (A-002), no COG rewriting (overviews only),
  no basemap style picker.
