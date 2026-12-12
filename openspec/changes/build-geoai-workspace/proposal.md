# Proposal — build-geoai-workspace

## Why

GeoMindLite now has a React map-first frontend, a bounded tool-calling agent, local workspace storage and GeoDataEngine-backed acquisition. The next product increment makes it a practical geospatial analysis workspace: users need inspectable layers, reliable multi-layer statistics, derived rasters, basic time series, repeatable user skills, and both browser-local and native desktop access.

## What Changes

- Extend the existing React application and FastAPI gateway; ship it as a loopback local web app and as a Tauri 2 desktop app using the same frontend build and Python services.
- Add a layer catalogue, raster metadata inspection, global/pixel and zonal statistics, multi-layer summaries, safe raster calculations, common indices, derived layers and editable symbology.
- Add basic point/ROI time-series extraction and chart-ready results.
- Extend the existing agent with typed geospatial tools that return structured values and provenance.
- Add natural-language skill authoring that generates validated declarative workflows, previews them, and requires user approval before saving or running.
- Add comprehensive architecture/development documentation and a staged implementation plan.

## Capabilities

### New
- geospatial-analysis
- basic-time-series
- user-skills
- desktop-runtime

### Modified
- agent-chat: register safe analysis and skill tools while preserving budgets, SSE and untrusted-output handling.
- scene-acquisition: expose acquired scene bands as layer-catalogue entries without changing the GeoDataEngine dependency contract.
- studio-frontend: add layer, analysis, time-series and skills workflows; support web/desktop runtime adapters.

## Non-goals

Vision/multimodal analysis, advanced temporal modelling, arbitrary user code execution, cloud hosting, multi-user collaboration, multi-agent frameworks, and edits to vendor/GeoDataEngine are excluded.

## Impact

New Python analysis/layer/skill services, API routes, SQLite migrations, React views/components, a Tauri 2 shell and sidecar packaging, tests and documentation. Existing workspace data and current API behavior must remain compatible.
