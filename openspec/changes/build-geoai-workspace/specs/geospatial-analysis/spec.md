# Spec Delta — geospatial-analysis

## Purpose

Define a first-class layer catalogue and deterministic geospatial analysis capabilities for raster/vector layers, including multi-layer statistics, zonal summaries, raster calculations, derived outputs and symbology.

## ADDED Requirements

### Requirement: Layer catalogue

The system SHALL maintain a workspace-scoped catalogue of displayable and analyzable layers. A layer SHALL have a stable ID, kind, workspace-relative location, content digest, spatial metadata, temporal metadata when known, source lineage and style metadata.

#### Scenario: Register acquired scene bands
- **WHEN** a scene download is successfully registered and supported raster bands are discovered
- **THEN** the system SHALL expose those bands as layer records linked to the source scene and SHALL preserve the scene registry record

#### Scenario: Inspect layer metadata
- **WHEN** a user or agent requests metadata for a layer ID
- **THEN** the system SHALL return CRS, bounds, dimensions, band descriptions, dtype, NoData and temporal/source metadata when available without loading the complete raster into memory

#### Scenario: Reject workspace path escape
- **WHEN** a layer record resolves to a path outside the active workspace
- **THEN** the system SHALL reject the read and return a typed security error

### Requirement: Global raster statistics

The system SHALL calculate descriptive statistics over valid pixels for a selected raster layer/band, including total count, valid count/fraction, NoData count, min, max, mean, standard deviation, median, configured percentiles and histogram metadata.

#### Scenario: Calculate global statistics
- **WHEN** a user requests statistics for a valid raster band
- **THEN** the system SHALL return the requested statistics, valid-pixel counts, method/approximation metadata and provenance

#### Scenario: Exclude invalid values
- **WHEN** a raster contains NoData, masked, NaN or infinite values
- **THEN** the system SHALL exclude them from numerical statistics and report valid and invalid counts

#### Scenario: Empty valid data
- **WHEN** the selected raster or window contains no valid pixels
- **THEN** the system SHALL return an explicit empty-data outcome and SHALL NOT report zeros as measured statistics

### Requirement: Zonal statistics

The system SHALL calculate descriptive raster statistics over a polygon/ROI target after validating and reprojecting its geometry to the raster CRS. The inclusion policy SHALL be explicit and recorded.

#### Scenario: Compute ROI summary
- **WHEN** a user requests a raster statistic for a saved ROI
- **THEN** the system SHALL return configured statistics, valid-pixel count/fraction, target coverage and provenance

#### Scenario: No spatial intersection
- **WHEN** a polygon does not intersect the raster footprint
- **THEN** the system SHALL return a typed no-intersection result without fabricating a value

### Requirement: Multi-layer statistics

The system SHALL support a single request over multiple selected layers and return per-layer/per-band statistics plus comparison metadata. A descriptive summary SHALL NOT silently resample or align source rasters.

#### Scenario: Compare several layers over one ROI
- **WHEN** a user selects multiple layers and one ROI for a statistics request
- **THEN** the system SHALL return separate statistics for every supported layer/band and disclose coverage, CRS, resolution and grid differences

#### Scenario: Incompatible pixelwise comparison
- **WHEN** a requested operation requires pixelwise alignment and inputs have incompatible grids
- **THEN** the system SHALL reject the operation or require an explicit alignment policy before processing

### Requirement: Safe raster calculation

The system SHALL support a restricted raster expression language and common spectral-index operations. Expressions SHALL be parsed and validated; arbitrary code execution SHALL NOT be permitted.

#### Scenario: Calculate normalized difference
- **WHEN** a user requests an index with valid named input bands
- **THEN** the system SHALL calculate the index with correct scale/offset, mask and NoData handling and register the result as a derived layer

#### Scenario: Invalid arithmetic
- **WHEN** an expression divides by zero or evaluates outside a function's valid domain
- **THEN** invalid output pixels SHALL become NoData and the result SHALL include warning/count metadata

#### Scenario: Unsupported expression
- **WHEN** a user submits an expression containing an unsupported operator, function or code construct
- **THEN** the system SHALL reject it without evaluating any part of the expression

### Requirement: Derived layer provenance

Every derived layer SHALL record source layer IDs and digests, operation/version, normalized parameters, target geometry, CRS/grid/mask/NoData policy, software version and output digest.

#### Scenario: Trace a derived result
- **WHEN** a user inspects provenance of a calculated layer
- **THEN** the system SHALL identify its inputs and processing parameters

### Requirement: Layer symbology

The system SHALL persist presentation-only styles for supported raster layers, including single-band stretch, palette, RGB band selection, opacity and NoData transparency. Style changes SHALL NOT modify raster pixel values.

#### Scenario: Customize raster style
- **WHEN** a user changes a layer's palette, stretch, RGB mapping or opacity
- **THEN** the map SHALL update the rendered appearance while source raster digest and numerical values remain unchanged

#### Scenario: Agent changes style
- **WHEN** the agent is asked to style a layer
- **THEN** it SHALL call the style tool with a validated layer ID and style document and SHALL NOT rewrite raster data
