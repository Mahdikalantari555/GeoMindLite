# Tasks — add-studio-frontend

## 1. Scaffold

- [ ] 1.1 web/ scaffold: package.json, vite.config (proxy :5174→:8000,
      singlefile), tsconfig strict, index.html, index.css (Tailwind 4),
      main.tsx, App.tsx layout (topbar + rail + map + chat).
- [ ] 1.2 lib/api.ts: typed client (envelope error handling, optional
      bearer), SSE frame reader; lib/types.ts; lib/store.tsx (context +
      reducer).
- [ ] 1.3 components/ui.tsx (Button/Card/Input/Badge/Spinner) + Topbar
      (health poll via /health).

## 2. Map

- [ ] 2.1 MapCanvas: maplibre init, basemap raster source, ROI geojson
      layer, scene tile layers from store, click-draw mode, fitBounds on
      map_action focus, add_roi on map_action.
- [ ] 2.2 Vitest: pure helpers (tile url builder, geojson from clicks,
      bounds parsing).

## 3. Views + chat rail

- [ ] 3.1 AcquireView: ROI create from drawn polygon, ROI list/select/
      delete, scene search form (sensor+dates), download with job progress
      (poll), scene layer toggles.
- [ ] 3.2 KnowledgeView: ingest (path + submit → job poll), asset list
      with delete, search with relevance bars, ask with citation cards and
      abstention badges.
- [ ] 3.3 SettingsView: status/readiness, LLM settings form (never renders
      stored key), runtime key apply.
- [ ] 3.4 ChatRail: SSE chat (fetch stream reader), tool cards, map_action
      dispatch, conversation list + selection, abstention/error badges.

## 4. Verification

- [ ] 4.1 bun install; bun run check (tsc strict) clean; bun test green;
      bun run build produces single-file dist.
- [ ] 4.2 Live smoke: gateway + `bun run dev`; browser automation runs the
      60-second demo (workspace → draw ROI → search → download → layer →
      ingest → ask → chat map_action) — recorded results in the change.
