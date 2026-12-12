# workspace-experience Specification

## Purpose

Define a coherent local-first GIS workspace in which data, layers, analysis, teaching and the GeoAI Agent remain connected to a persistent map.

## ADDED Requirements

### Requirement: Balanced workspace layout

The application SHALL provide a persistent map workspace alongside a navigable Workspace panel and GeoAI Agent panel. Panels SHALL support collapse/expand and resizing on wide screens, and SHALL adapt to drawer/tab navigation on narrow screens.

#### Scenario: Wide workspace

- **WHEN** the application opens on a wide viewport
- **THEN** the user can view the map, workspace tools and Agent simultaneously and resize or collapse either side panel

#### Scenario: Narrow workspace

- **WHEN** the application opens on a narrow viewport
- **THEN** navigation uses drawers or tabs and does not force three unusably narrow columns

### Requirement: Layer management

The application SHALL provide a layer manager for registered raster and vector layers with visibility, ordering, opacity, rename, remove, zoom-to and metadata/source inspection where supported by the layer API.

#### Scenario: Inspect and organize layers

- **WHEN** the user opens the Layers panel
- **THEN** registered layers are listed with kind, visibility and source metadata, and the user can reorder or toggle them without changing source data

### Requirement: Persistent layer styling

The application SHALL expose style controls appropriate to a layer's data type and SHALL persist supported style changes through the gateway. Styling SHALL affect rendering only and SHALL NOT mutate source raster/vector data.

#### Scenario: Raster style edit

- **WHEN** the user changes a supported raster band, RGB assignment, stretch or color ramp
- **THEN** the map rendering updates and the style remains after workspace reload

#### Scenario: Unsupported style capability

- **WHEN** the backend cannot support a requested style property
- **THEN** the UI omits or disables that control and explains the limitation rather than implying the style was saved

### Requirement: Teach Agent separation

The application SHALL distinguish approved Memory from executable Skills and SHALL provide a dedicated Teach Agent management surface while allowing natural-language teaching through chat.

#### Scenario: Teach a new rule

- **WHEN** a user teaches the Agent a domain rule in chat
- **THEN** the Agent presents a candidate interpretation and asks the user to approve or edit it before saving

#### Scenario: Manage memory

- **WHEN** a user opens Teach Agent Memory
- **THEN** approved memories can be inspected, edited, disabled or deleted with provenance and timestamps where available

#### Scenario: Manage skills

- **WHEN** a user opens Teach Agent Skills
- **THEN** the user can create or edit a constrained declarative workflow, inspect its steps, validate and approve it, and review run history without requiring raw JSON for ordinary tasks

### Requirement: Acquisition parameter review

The acquisition workflow SHALL expose the AOI, sensor/product and date range, plus quality filters supported by the selected source. Before downloading, the user SHALL be able to review selected scenes and effective parameters.

#### Scenario: Review before download

- **WHEN** a user selects scenes for download
- **THEN** the UI displays the AOI, sensor, date range and supported quality filters and requires an explicit download action

#### Scenario: Unsupported filter

- **WHEN** a selected source does not support a filter
- **THEN** the UI does not offer that filter as if it were effective

### Requirement: Agent-driven and direct workflows

The user SHALL be able to invoke supported acquisition and analysis operations through either direct UI controls or the Agent, with both paths using the same gateway contracts and producing equivalent persisted outputs.

#### Scenario: Agent result becomes a layer

- **WHEN** the Agent completes a supported geospatial operation
- **THEN** its result is registered and presented as an inspectable workspace layer/result with provenance
