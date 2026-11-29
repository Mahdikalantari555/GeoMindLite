# Spec Delta — studio-frontend

## Purpose

The single map-first frontend: gateway-only networking, map center with
gateway-served layers, agent chat rail that drives the map, acquisition
and knowledge views, settings — with abstention as a first-class UI state.

## ADDED Requirements

### Requirement: Gateway-only networking

The frontend SHALL send every request to the gateway origin (`/api/...`
through the dev proxy / same origin in production). Basemap and scene
tiles SHALL load through gateway routes. An optional bearer token MAY be
attached from local settings.

#### Scenario: No third-party browser traffic
- **WHEN** the app loads the map, searches scenes, or chats
- **THEN** all HTTP requests target the gateway origin only

### Requirement: Map-first layout with agent rail

The main screen SHALL present: top bar (gateway health + workspace + LLM
status), a view rail (Acquire / Knowledge / Settings), the map canvas as
the persistent center, and an agent chat rail. The map SHALL render the
gateway basemap, ROI polygons, and scene XYZ tile layers the user toggles.

#### Scenario: Chat drives the map
- **WHEN** an SSE chat turn emits map_action events (focus / add_roi)
- **THEN** the map fits the given bounds and renders the new ROI polygon without a page reload

#### Scenario: Scene layers on the map
- **WHEN** a downloaded scene's layer is toggled on
- **THEN** its gateway tile URL renders as a raster layer over the basemap

### Requirement: Acquisition workflow

AcquireView SHALL let the user draw an ROI by clicking map vertices and
saving it (POST /rois), search scenes per sensor and date range, start
downloads (202 → job progress), and toggle downloaded scenes as map layers.

#### Scenario: Draw-save-search-download
- **WHEN** a user draws an ROI, saves it, searches a date range, and starts a download
- **THEN** job progress is visible and the finished scene becomes a togglable layer

### Requirement: Knowledge workflow with abstention states

KnowledgeView SHALL list assets (with delete), ingest files by workspace
path, run hybrid search (relevance shown), and ask questions. Answers SHALL
render citations as resolved segment references; abstentions SHALL render
as explicit states (llm_unconfigured / no_evidence / citation_required /
llm_unavailable / insufficient_evidence) — never as silent empty output.

#### Scenario: Cited answer rendering
- **WHEN** an ask returns a grounded answer
- **THEN** each citation renders with its source title and locator, or the abstention reason renders in a distinct state

### Requirement: Settings persistence and secret handling

SettingsView SHALL show gateway version, workspace readiness (full /
degraded search), and LLM settings (base URL, model id, key env name).
A runtime API key field SHALL be write-only: submitted via
PUT /workspace/settings, never rendered back.

#### Scenario: Runtime key write-only
- **WHEN** the user submits an API key
- **THEN** the UI confirms application but never displays the stored value (the gateway does not return it)
