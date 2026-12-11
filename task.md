# GeoMindLite — Execution Task Checklist

**Source of truth:** openspec/changes/build-geoai-workspace/tasks.md  
**Status:** all tasks pending; this file is a compact cross-phase handoff checklist.

## Baseline
- [ ] Inspect branch/worktree/submodule and preserve user changes.
- [ ] Reconcile studio frontend OpenSpec task/archive state.
- [ ] Run and record baseline backend/frontend checks.
- [ ] Verify non-empty local raster tile rendering.

## Geospatial core
- [ ] Add layer catalogue and metadata inspection.
- [ ] Register acquired scene bands as layers.
- [ ] Implement global and zonal raster statistics.
- [ ] Implement multi-layer summaries and grid compatibility reporting.
- [ ] Implement safe raster expressions and common indices.
- [ ] Persist derived layers and provenance.
- [ ] Implement style schema and map symbology controls.
- [ ] Implement basic point/ROI time-series extraction and CSV/JSON export.

## Agent and skills
- [ ] Add typed geospatial tools to existing agent registry.
- [ ] Return structured analysis outputs and provenance references.
- [ ] Define safe, versioned user-skill DSL.
- [ ] Add natural-language skill draft generation.
- [ ] Add validation, preview and explicit approval.
- [ ] Add deterministic bounded runner, version history and audit.

## User interface
- [ ] Add layer browser and metadata panel.
- [ ] Add global/zonal/multi-layer statistics UI.
- [ ] Add index/raster calculator and derived-layer UI.
- [ ] Add symbology editor and legend.
- [ ] Add basic time-series chart and export.
- [ ] Add skill create/preview/save/run/history UI.
- [ ] Preserve chat-on-map interaction in both runtime modes.

## Runtime and release
- [ ] Serve React build from local FastAPI gateway.
- [ ] Harden loopback API auth, origin/host policy and token bootstrap.
- [ ] Add Tauri 2 shell and runtime adapter.
- [ ] Add sidecar readiness, process supervision and graceful shutdown.
- [ ] Add native workspace picker and least-privilege permissions.
- [ ] Build onedir sidecar with GDAL/PROJ assets.
- [ ] Run full tests, lint, type-check, frontend build and synthetic E2E.
- [ ] Run live data smoke separately.
- [ ] Build and smoke-test the first declared desktop platform.
- [ ] Update documentation/status and review full diff.
- [ ] Group related changes into meaningful commits; publish branch/PR for review.

## Handoff rules
- Check boxes only after the corresponding work is complete and verified.
- Mark mock/synthetic verification as such; never call it live.
- If blocked, record exact command, error and continuation steps in the OpenSpec tasks file.
- Do not edit GeoDataEngine or CropStress Agent.
