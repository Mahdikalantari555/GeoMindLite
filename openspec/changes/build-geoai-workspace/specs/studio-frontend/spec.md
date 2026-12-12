# Spec Delta — studio-frontend

## Purpose

Extend the existing map-first React frontend with layer analysis, basic time-series and natural-language skill workflows while keeping one frontend for local browser and Tauri desktop runtimes.

## MODIFIED Requirements

### Requirement: Map-first application layout

The frontend SHALL retain the persistent map canvas and agent chat rail while adding layer catalogue, analysis and skills workflows.

#### Scenario: Select a layer for analysis
- **WHEN** a user selects one or more layers from the layer catalogue
- **THEN** the UI SHALL expose metadata and supported analysis actions without navigating away from the map context

#### Scenario: Show analysis output
- **WHEN** a geospatial analysis completes
- **THEN** the UI SHALL show structured statistics or time-series results and provide a map action to display any generated layer

### Requirement: Gateway-only networking

The frontend SHALL continue to route all application API, data and tile requests through the local gateway in both browser and desktop modes. The Tauri bridge SHALL be isolated behind a runtime adapter.

#### Scenario: Browser mode without Tauri
- **WHEN** the app runs in a standard browser
- **THEN** the frontend SHALL use the web runtime adapter and SHALL NOT require Tauri globals

#### Scenario: Tauri mode
- **WHEN** the app runs inside the Tauri WebView
- **THEN** the frontend SHALL obtain API endpoint and runtime capabilities through the desktop adapter while continuing to use the same API contracts

### Requirement: Skills workflow

The frontend SHALL provide a natural-language skill authoring and management experience.

#### Scenario: Review a generated skill
- **WHEN** the agent returns a skill draft
- **THEN** the UI SHALL show its inputs, steps, outputs, warnings and required permissions and SHALL require explicit approval before save or execution
