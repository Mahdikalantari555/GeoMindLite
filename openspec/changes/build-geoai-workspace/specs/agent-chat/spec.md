# Spec Delta — agent-chat

## Purpose

Extend the existing bounded map agent so it can inspect geospatial layers, request deterministic analysis, create derived layers, extract basic time series and draft/run approved user skills.

## MODIFIED Requirements

### Requirement: Bounded tool-calling agent

The agent SHALL retain its configured iteration, tool-call and wall-clock budgets while exposing only registered tools with typed JSON-schema parameters. Tool output SHALL remain untrusted data and SHALL NOT be interpreted as instructions.

#### Scenario: Multi-layer analysis request
- **WHEN** a user asks the agent to summarize several available layers
- **THEN** the agent SHALL resolve layer IDs, call the deterministic multi-layer statistics tool, and explain the returned structured result without estimating values itself

#### Scenario: Missing layer or target
- **WHEN** a requested layer, band, ROI or point target cannot be resolved
- **THEN** the agent SHALL report the missing input and SHALL NOT fabricate an analysis result

#### Scenario: Budget exhaustion
- **WHEN** an analysis plan reaches the existing agent execution budget
- **THEN** the agent SHALL stop further tool calls and report that the operation was not completed

### Requirement: Map-action events

The agent SHALL continue to emit typed map-action events for supported map interactions and SHALL be able to focus the map on selected layers, ROIs or analysis outputs.

#### Scenario: Display a derived layer
- **WHEN** an analysis tool returns a registered derived layer ID and the user requests to view it
- **THEN** the agent SHALL emit a typed map action referencing that layer ID and the frontend SHALL display the corresponding layer

### Requirement: Natural-language skill authoring integration

The agent SHALL be able to draft a user skill from a natural-language routine description, but it SHALL NOT save or execute the draft without explicit user approval.

#### Scenario: Draft then approve
- **WHEN** a user asks the agent to remember a repeatable geospatial workflow
- **THEN** the agent SHALL return a validated skill draft for preview and SHALL wait for an explicit save/run action
