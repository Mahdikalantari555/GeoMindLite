# Spec Delta — scene-acquisition

## Purpose

Extend the existing scene-acquisition capability so supported downloaded raster bands can be represented as first-class layers while preserving the GeoDataEngine adapter boundary.

## MODIFIED Requirements

### Requirement: GeoDataEngine adapter boundary

The system SHALL use GeoDataEngine through the existing GeoMindLite adapter only. The vendored GeoDataEngine submodule SHALL remain read-only, and tests SHALL use a fake adapter rather than live provider calls.

#### Scenario: Register acquired bands
- **WHEN** a scene download completes and its output files and metadata are validated
- **THEN** GeoMindLite SHALL register the scene as it does today and SHALL create or update corresponding layer-catalogue entries for supported bands

#### Scenario: Unsupported or missing band output
- **WHEN** an acquisition result contains unsupported formats, missing files or ambiguous band metadata
- **THEN** the adapter/service SHALL preserve the scene acquisition result where valid, report the unsupported band state, and SHALL NOT create a broken layer entry

### Requirement: Idempotent scene download

The system SHALL preserve existing idempotent scene registration and background-job behavior when adding layer registration.

#### Scenario: Repeat an existing download
- **WHEN** the same scene is requested again for the same ROI
- **THEN** the service SHALL reuse the existing scene registration and SHALL avoid duplicate layer records for the same source file/content identity
