# Proposal: Redesign the GeoAI Workspace UX

## Why

The current React workspace exposes acquisition, document knowledge, analysis and skills as separate utility views around a map and a basic chat rail. Users cannot easily understand what the agent is doing, recover interrupted work, teach reusable domain knowledge, or manage layers as a coherent GIS workspace. The current chat uses a custom SSE event shape, while job state is process-local.

## What changes

- Establish a balanced, resizable GIS workspace with persistent map, workspace tools and GeoAI Agent surfaces.
- Replace the generic Knowledge destination with a focused Teach Agent experience: teach through chat; review and manage confirmed Memory and declarative Skills in a dedicated panel.
- Improve acquisition controls and layer management, including metadata and raster/vector styling.
- Adopt Vercel AI SDK UI for React chat streaming through a compatibility adapter; retain FastAPI and the Python agent/tool runtime.
- Add durable agent-run and job state, ordered activity events, replay after reconnect, and honest progress/cancellation semantics.

## Capabilities touched

- `agent-chat`: streaming protocol, run lifecycle, activity timeline and conversation restoration.
- `gateway-core` / `workspace-storage`: durable run/job records and event replay.
- `scene-acquisition`: complete acquisition parameter UX.
- `user-skills`: Teach Agent information architecture and approval workflow.
- New `workspace-experience`: layout, layer management, styling and interaction contracts.

## Non-goals

- No desktop/Tauri or AppImage work.
- No online deployment, multi-agent framework, model fine-tuning or vision workflow.
- No replacement of FastAPI, GeoDataEngine, MapLibre or the existing Python agent/tool registry.
- No arbitrary Python/JavaScript/shell execution in Skills.
- No fabricated ETA, hidden chain-of-thought display, or automatic destructive GIS actions.
