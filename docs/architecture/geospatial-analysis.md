# Geospatial Layers, Statistics, Derived Products and Basic Time Series

## 1. Scope

This document defines the first deterministic analysis layer:
- First-class layer catalogue.
- Raster and vector metadata inspection.
- Single-layer and multi-layer descriptive statistics.
- Pixel/global and zonal statistics.
- Raster calculations and common spectral indices.
- User-controlled map symbology.
- Basic point and polygon time-series extraction.

Advanced modelling, forecasting, anomaly detection, change-point detection and vision analysis are out of scope.

## 2. Core terminology

- **Source scene:** acquired satellite observation registered by the existing scene service.
- **Source layer:** band or vector dataset originating from an acquired scene or imported file.
- **Derived layer:** new raster/vector/table created by a deterministic processing operation.
- **Layer catalogue:** workspace index of all displayable and analyzable layers.
- **Analysis target:** whole valid raster extent, ROI, polygon, multipolygon or point.
- **Zonal statistics:** summary of raster values intersecting a polygonal target.
- **Time series:** ordered observations from multiple dates for a selected layer/band and spatial target.

A scene and a layer are not interchangeable. One scene can produce many bands/layers; one derived layer can depend on multiple source layers.

## 3. Layer catalogue

Each layer needs:
- Stable ID, name, kind (raster/vector/table) and source type.
- Workspace-relative URI/path and content digest.
- CRS, spatial bounds and optional geometry type.
- Raster width, height, affine transform, band count, per-band name/description, dtype, NoData, resolution and units if known.
- Temporal metadata: acquisition date/time, temporal coverage and source scene identifier.
- Lineage: parent layer IDs, source asset/scene IDs and operation manifest.
- Style: renderer type, selected bands, min/max or percentile stretch, palette, opacity, visibility and NoData transparency.
- Validation status and warnings.

Metadata inspection must be lazy and cheap. It must not scan every pixel simply to list layers. Paths stored in the catalogue are relative to the workspace root; resolve paths and enforce containment before opening them.

## 4. Statistics

### 4.1 Global/pixel-level descriptive statistics

For each raster band calculate:
- Total pixel count and valid pixel count.
- NoData/masked pixel count and valid fraction.
- Minimum and maximum.
- Mean and standard deviation.
- Median and configured percentiles (default p02, p25, p50, p75, p98).
- Histogram bins and counts.
- Optional units and value interpretation.

"Pixel-level statistics" means statistics over valid pixels of a layer or selected raster window, not a full export of every pixel value. Per-pixel values are available through sampling/extraction tools where appropriate.

### 4.2 Zonal statistics

For a polygon/ROI:
- Validate geometry and CRS.
- Reproject geometry to raster CRS.
- Rasterize/mask polygon using an explicit inclusion policy.
- Calculate count, valid fraction, min, max, mean, standard deviation, median and configured percentiles.
- Return target area and raster coverage metadata.
- Report empty intersections and all-NoData zones as typed outcomes, not fabricated zeros.

Boundary inclusion, all_touched and pixel-center semantics must be explicit in request parameters and provenance. Default should be deterministic and documented (pixel-center inclusion unless project conventions dictate otherwise).

### 4.3 Multi-layer statistics and comparison

The agent and UI may request statistics for several layers in one operation. Results remain separated by layer and band, with an optional comparison table. A comparison may include:
- Side-by-side descriptive summaries for the same target.
- Valid-data coverage differences.
- Grid compatibility status.
- Clear warning when layers use different CRS, resolution, bounds, masks or temporal dates.

Do not compute pixelwise differences/correlation unless inputs have been aligned under an explicit, recorded policy. A summary request must never silently resample layers.

### 4.4 Numerical and memory behavior

- Use Rasterio/GDAL block windows for large rasters.
- Exclude NoData, masked pixels, NaN and infinite values.
- Use stable online algorithms for count/mean/variance.
- Median/percentiles may require bounded histograms, sampled estimates or temporary disk-backed arrays. The API identifies exact versus approximate statistics and includes the algorithm/method.
- Histograms define bin edges and underflow/overflow handling.
- Preserve float precision; do not cast scientific values to 8-bit for analysis.
- Do not use display-stretched values as analytical input.

## 5. Raster calculations and spectral indices

A typed raster expression service supports safe arithmetic and common operations over named input bands/layers:
- Addition, subtraction, multiplication, division, power with bounded exponent, min/max, clamp, absolute value, square root, logarithm where domain-valid, and normalized difference.
- Common indices such as NDVI, NDMI, NDWI and SAVI only when required input bands are available and sensor band mapping is known.
- Each operation declares required bands, valid input domains, scale/offset handling, output dtype, units and NoData propagation.
- Division by zero and invalid domains produce NoData plus counts/warnings, not infinities.
- User expressions are parsed into a safe expression tree; never use Python eval, exec or shell execution.
- Outputs are written to GeoTIFF/COG-compatible files in a derived-data directory, registered as derived layers, and styled separately from analytical values.

Band names must be resolved from actual layer metadata and sensor mapping. Never assume every sensor names its NIR/red bands identically.

## 6. Map symbology

Style is presentation metadata and must not mutate raster values.

Supported first increment:
- Single-band continuous raster with min/max or percentile stretch.
- Palette/color ramp.
- RGB composite with explicit red/green/blue band selection.
- Opacity and visibility.
- NoData transparency.
- Legend labels and units where known.

The user may change style through UI or natural-language commands. The agent's style tool changes only the layer style record. It does not rewrite the raster. Style validation rejects missing bands, invalid ranges, unsupported palette values and non-finite parameters.

## 7. Basic time series

### 7.1 Supported workflow

Given a collection of dated layers/scenes, selected band/index, and point or polygon/ROI target:
1. Resolve observation dates and band identity.
2. Validate target geometry and coordinate reference system.
3. Determine grid compatibility for all observations.
4. Extract one point value or polygon zonal summary per observation.
5. Return chronologically ordered values and observation metadata.
6. Render a chart and optionally export CSV/JSON.

For point extraction, the first increment uses a documented pixel selection rule (nearest pixel / containing pixel). Bilinear interpolation is deferred unless explicitly implemented and tested.

For polygon targets, the first increment supports a selected summary statistic (default mean) and valid-pixel count per date.

### 7.2 Output fields

Each observation includes date/time and source scene/layer ID, band/index and units when known, value/statistic, valid pixel count and valid fraction for polygon targets, NoData/missing observation reason, and source provenance reference.

Missing observations remain explicit gaps; do not interpolate silently.

### 7.3 Grid policy

Time-series values across dates can be compared only when target extraction semantics are stable. If grids differ:
- Point sampling uses the same geographic point and documented per-date pixel lookup.
- Polygon statistics reproject the target for each raster and report per-date coverage.
- Pixelwise time-series cubes are not part of this increment.
- No automatic reprojection/resampling of entire rasters is required for basic point/zonal extraction.

### 7.4 Out of scope

Trend lines, forecasting, anomaly detection, phenology segmentation, change-point detection, smoothing, gap filling, temporal composites and model-based uncertainty are explicitly deferred.

## 8. Provenance

Every analysis result and derived layer preserves:
- Input layer IDs and content digests.
- Operation and version.
- Target geometry ID/digest.
- Band selection and normalized parameters.
- CRS, transform, resolution, mask and NoData policies.
- Exact/approximate algorithm and relevant software versions.
- Warnings, counts and output digest.
- Timestamp and job ID.

The agent refers to the analysis result ID or output layer ID when explaining findings.

## 9. Agent tool contract

Candidate tools (final names defined by implementation):
- layer_list, layer_inspect.
- raster_statistics for one or many layers and optional ROI.
- zonal_statistics.
- raster_calculate / index_calculate.
- layer_style_update.
- time_series_extract.
- analysis_result_read.

Tools accept stable IDs and typed arguments, not arbitrary filesystem paths. All large operations use background jobs.

## 10. Failure modes

Return typed, actionable errors for missing layer/band, unsupported raster driver or non-raster layer, invalid geometry/CRS, empty intersection, incompatible grid for an operation requiring alignment, all-NoData target, invalid expression or missing required bands, output path collision or insufficient disk space, and cancelled/failed jobs.

## 11. Test matrix

Use synthetic GeoTIFFs with known values:
- Integer and float raster.
- NaN, infinity, explicit NoData and internal mask.
- Projected and geographic CRS.
- Polygon crossing raster edge; polygon outside extent.
- Multi-band rasters and sensor band aliases.
- Different resolutions/transforms.
- Large tiled raster to prove windowed processing.
- Division by zero and normalized-difference edge cases.
- Deterministic output digest/provenance.
- Time series with missing dates and mixed grids.
