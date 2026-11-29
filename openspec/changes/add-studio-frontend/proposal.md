# Proposal — add-studio-frontend

## Why

The gateway is complete but has no face. The product promise — chat on the
map — needs one lean frontend: map-first layout with an agent chat rail
that drives the map. Fresh build against OUR API (not a 6,300-line port),
using GeoMind Studio's proven stack: React 19 + MapLibre + Tailwind 4 +
single-file build, zero state libraries.

## What Changes

- `web/`: Vite + React 19 + TS strict + Tailwind 4 + `vite-plugin-singlefile`;
  dev server :5174 proxies `/api` → :8000.
- Layout: top bar (workspace + LLM status), left view rail, center map,
  right chat rail.
- Map: basemap via gateway proxy (`/api/v1/basemap/...`), scene XYZ layers
  via `/api/v1/data/tiles/...`, click-to-draw ROI polygons, map_action
  handling from chat (focus → fitBounds, add_roi → draw layer).
- Views:
  - `AcquireView`: ROI list/create (draw on map), scene search
    (sensor/date), download jobs (202 + progress), scene layers toggle.
  - `KnowledgeView`: ingest by workspace path, asset list + delete, search
    with relevance bars, ask (cited answers, abstention states).
  - `SettingsView`: workspace status/readiness, LLM provider settings
    (base URL, model, key-env name), runtime key input (never echoed back).
  - `ChatRail`: SSE chat with tool cards (tool_call/tool_result),
    map_action handling, conversation list, abstention display.
- `lib/api.ts`: typed fetch client (optional bearer token from
  localStorage), SSE reader for chat.
- vitest unit tests for api parsing + SSE reader; `bun run check` (tsc).

## Capabilities

### New Capabilities

- `studio-frontend`: the single map-first frontend contract — map layers,
  ROI drawing, acquisition UI, knowledge UI, settings, SSE chat rail.

### Modified Capabilities

(none)

## Impact

- New `web/` tree; no gateway changes (existing API suffices).
- Dependencies (runtime): react, react-dom, maplibre-gl, lucide-react,
  clsx, tailwind-merge. Dev: vite, tailwind, vitest, typescript.

## Non-goals

- No i18n/RTL (English only, per owner), no command palette, no training
  view (geolearn out of v1), no component-library (hand-rolled ui.tsx),
  no Playwright e2e (change 7), no token-level streaming rendering.
