# Design — add-studio-frontend

## Context

Gateway routes are final (changes 1–5). GeoMind Studio proves the stack
(React 19 + maplibre-gl 4.x + Tailwind 4 + vite-plugin-singlefile, 6 deps,
no state lib). Its 6,300 lines shrink by dropping i18n, training, ops,
resources, command palette, provider catalog UI.

## Goals / Non-Goals

**Goals:** the 60-second demo works end-to-end in the browser.
**Non-Goals:** see proposal.

## Decisions

1. **Fresh build, not a port** — GeoMind's api.ts (1052 lines) targets a
   different API surface (22 routers). Ours is ~250 typed lines.
2. **State**: one React context with useReducer (workspace status, rois,
   scenes, layers, chat). No external store — GeoMind proved it suffices.
3. **ROI drawing**: click-to-add vertices on the map (AcquireView mode),
   Enter/double-click or button to finish; GeoJSON built client-side.
   No mapbox-gl-draw dependency.
4. **SSE chat**: fetch + ReadableStream reader parsing `data: {...}`
   frames (EventSource can't POST). Reconnect not needed (single turn per
   request). Chat rail maps events: status→spinner stage, tool_call/
   tool_result→cards, message→bubble, map_action→store dispatch, error→
   typed badge, done→unlock input.
5. **Map layers**: raster sources with tile URL templates
   `/api/v1/basemap/{z}/{x}/{y}.png` and
   `/api/v1/data/tiles/{sceneRowId}/{z}/{x}/{y}.png?bands=red,green,blue`.
   Scene layer visibility in store; ROI GeoJSON in a geojson source.
6. **Styling**: Tailwind 4 utilities + a tiny ui.tsx (Button, Card, Input,
   Badge, Spinner). Logical properties only (ps/pe) for future RTL.
7. **Tests**: vitest for the api client (JSON parse, envelope errors, SSE
   frame reader over a mocked stream). Component tests deferred to change 7.

## Risks / Trade-offs

- [maplibre bundle size in singlefile build] → accepted (~800KB inlined);
  documented; production can switch to hosted assets later.
- [Click-draw UX is minimal] → fine for v1 owner workflow; polish later.

## Migration Plan

New tree; nothing to migrate.

## Open Questions

None.
