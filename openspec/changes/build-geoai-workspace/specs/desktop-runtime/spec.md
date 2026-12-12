# Spec Delta — desktop-runtime

## Purpose

Support a local browser application and a Tauri desktop application using one React frontend, one Python backend and one workspace format.

## ADDED Requirements

### Requirement: Shared application across runtimes

The system SHALL provide the same React application and feature behavior in local browser and Tauri desktop modes. Both modes SHALL use the same versioned FastAPI contracts and Python services.

#### Scenario: Same workspace behavior
- **WHEN** a user opens the same workspace through browser and desktop applications
- **THEN** both runtimes SHALL expose the same layers, analyses, skills, settings and job history subject to the same workspace state

#### Scenario: No Tauri dependency in browser mode
- **WHEN** the React application runs in a normal browser without Tauri globals
- **THEN** all core features SHALL remain usable and the runtime adapter SHALL use browser-safe behavior

### Requirement: Local browser application

The gateway SHALL be able to serve the production React build from loopback using the same origin as its API. API routes SHALL take precedence over the SPA fallback.

#### Scenario: Launch browser app
- **WHEN** the user starts the local web application
- **THEN** the gateway SHALL serve the React application and API from a loopback origin without requiring Tauri

#### Scenario: Unknown API route
- **WHEN** a client requests an unknown API path
- **THEN** the gateway SHALL return a structured API 404 and SHALL NOT return index.html

### Requirement: Tauri backend lifecycle

The Tauri shell SHALL launch and supervise a Python backend sidecar, wait for a readiness handshake and terminate the sidecar cleanly on application exit.

#### Scenario: Desktop startup
- **WHEN** the user launches the desktop application
- **THEN** Tauri SHALL start the backend, receive its loopback port and runtime session credential through a controlled handshake, and load React only after readiness

#### Scenario: Backend startup failure
- **WHEN** the sidecar fails or does not become ready within the configured timeout
- **THEN** the desktop UI SHALL display an actionable startup error and the shell SHALL clean up the child process

#### Scenario: Desktop shutdown
- **WHEN** the user closes the desktop application
- **THEN** the shell SHALL stop the sidecar, close workspace resources and avoid leaving an orphan backend process

### Requirement: Local API security

Production local mode SHALL bind to loopback, require a per-launch session token for non-health API routes, validate host/origin policy and avoid wildcard CORS. Tokens SHALL NOT be placed in URLs or persistent frontend storage.

#### Scenario: Unauthorized local request
- **WHEN** an unrelated local webpage sends a request to the gateway without the session credential
- **THEN** the gateway SHALL reject the request

#### Scenario: Tauri runtime bootstrap
- **WHEN** the desktop shell initializes React
- **THEN** it SHALL provide the API endpoint and token through a controlled bootstrap channel and SHALL NOT expose secrets in query parameters or logs

### Requirement: Native workspace selection

Tauri SHALL use a native folder picker for workspace selection while browser mode SHALL use an explicit browser-compatible flow. Both modes SHALL validate the selected workspace path on the backend.

#### Scenario: Select desktop workspace
- **WHEN** a user selects a folder through the desktop UI
- **THEN** the shell SHALL pass the selected path through a narrow command and the backend SHALL validate and open it

### Requirement: Desktop packaging

The first desktop packaging target SHALL use a directory-based Python sidecar bundle and include required GDAL/PROJ runtime assets. The release SHALL declare tested OS/architecture pairs.

#### Scenario: Package and run
- **WHEN** a desktop bundle is produced for a declared platform
- **THEN** the packaged application SHALL start the sidecar, open a workspace, render a raster layer and shut down cleanly on that platform
