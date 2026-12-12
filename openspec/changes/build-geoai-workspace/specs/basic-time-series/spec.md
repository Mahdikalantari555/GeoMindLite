# Spec Delta — basic-time-series

## Purpose

Define basic, reproducible extraction of dated raster values for a point or polygon/ROI and return chart-ready observations.

## ADDED Requirements

### Requirement: Basic time-series extraction

The system SHALL extract a chronological sequence of observations from dated layers/scenes for a selected band/index and point or polygon/ROI target.

#### Scenario: Point time series
- **WHEN** a user selects a point, a dated layer collection and a band/index
- **THEN** the system SHALL return one documented pixel-sampling value per available observation in chronological order with date and source layer/scene ID

#### Scenario: Polygon time series
- **WHEN** a user selects a polygon/ROI and a dated layer collection
- **THEN** the system SHALL return the selected zonal statistic (default mean) and valid-pixel count/fraction for each observation

#### Scenario: Missing observation
- **WHEN** a date has no source layer or the target contains no valid pixels
- **THEN** the result SHALL preserve an explicit missing observation and reason rather than silently interpolating or dropping the gap

### Requirement: Temporal and spatial metadata

Each observation SHALL include its date/time, source layer/scene, selected band/index, units when known, value/statistic, valid-pixel count where applicable, target, sampling rule and provenance reference.

#### Scenario: Different source grids
- **WHEN** observations use different CRS, transforms or resolutions
- **THEN** the system SHALL apply documented point/polygon extraction semantics per observation and SHALL report per-observation coverage; it SHALL NOT silently resample complete rasters

### Requirement: Chart-ready result and export

The system SHALL return ordered values suitable for a line chart and support CSV/JSON export of the extracted series.

#### Scenario: Render extracted series
- **WHEN** extraction completes successfully
- **THEN** the UI SHALL render a date/value chart, identify missing observations, and link to source layers and analysis result

### Requirement: Basic scope boundary

The first implementation SHALL NOT perform forecasting, trend inference, anomaly detection, change-point detection, phenology modelling, smoothing or automatic gap filling.

#### Scenario: Advanced temporal request
- **WHEN** a user asks for an out-of-scope advanced temporal model
- **THEN** the agent SHALL explain that the current version supports extraction and visualization only and SHALL NOT imply that an advanced analysis was performed
