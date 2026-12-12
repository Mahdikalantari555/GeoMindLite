import { useEffect, useState } from "react";
import { api, ApiError } from "../lib/api";
import { useStore } from "../lib/store";
import { Badge, Button, Card, Input, Spinner } from "../components/ui";
import type { MapHandle } from "../components/MapCanvas";
import type { Job, SceneInfo } from "../lib/types";

export function AcquireView(props: { map: MapHandle | null }) {
  const { state, dispatch, refresh } = useStore();
  const [roiName, setRoiName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [sensor, setSensor] = useState("landsat");
  const [selectedRoiId, setSelectedRoiId] = useState("");
  const [dateFrom, setDateFrom] = useState("2024-05-01");
  const [dateTo, setDateTo] = useState("2024-09-30");
  const [maxCloudCover, setMaxCloudCover] = useState(100);
  const [scenes, setScenes] = useState<SceneInfo[]>([]);
  const [searching, setSearching] = useState(false);
  const [downloads, setDownloads] = useState<Record<string, Job>>({});

  const drawing = state.drawPoints !== null;
  const filteredScenes = scenes.filter(
    (scene) => scene.cloud_cover === null || scene.cloud_cover <= maxCloudCover,
  );

  async function saveRoi() {
    const points = state.drawPoints ?? [];
    if (points.length < 3 || !roiName) {
      setError("Need a name and at least 3 vertices.");
      return;
    }
    const ring = [...points, points[0]];
    try {
      await api.createRoi(roiName, {
        type: "Polygon",
        coordinates: [ring],
      });
      dispatch({ type: "draw-cancel" });
      setRoiName("");
      setError(null);
      await refresh();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e));
    }
  }

  async function runSearch() {
    if (!selectedRoiId) {
      setError("Select an ROI first.");
      return;
    }
    if (!dateFrom || !dateTo || dateFrom > dateTo) {
      setError("Choose a valid date range (start date must not be after end date).");
      return;
    }
    setSearching(true);
    setError(null);
    try {
      const found = await api.searchScenes(selectedRoiId, sensor, dateFrom, dateTo);
      setScenes(found);
    } catch (e) {
      setError(e instanceof ApiError ? `${e.code}: ${e.message}` : String(e));
    } finally {
      setSearching(false);
    }
  }

  async function download(scene: SceneInfo) {
    try {
      const { job_id } = await api.downloadScene(
        selectedRoiId, scene.scene_id, sensor, dateFrom, dateTo,
      );
      setDownloads((prev) => ({
        ...prev,
        [scene.scene_id]: { job_id, kind: "scene-download", status: "running", progress: 0, stage: null, error_code: null },
      }));
      void api.waitForJob(job_id, (job) => {
        setDownloads((prev) => ({ ...prev, [scene.scene_id]: job }));
      }).then(refresh).catch((cause) => {
        setError(cause instanceof ApiError ? cause.message : String(cause));
      });
    } catch (e) {
      setError(e instanceof ApiError ? `${e.code}: ${e.message}` : String(e));
    }
  }

  function toggleLayer(sceneRowId: string, label: string) {
    dispatch({ type: "toggle-layer", sceneRowId, label, bands: "red,green,blue" });
  }

  useEffect(() => {
    if (!state.rois.some((roi) => roi.id === selectedRoiId)) {
      setSelectedRoiId(state.rois[0]?.id ?? "");
    }
  }, [state.rois, selectedRoiId]);

  useEffect(() => {
    if (drawing && props.map) {
      props.map.fitBounds([47.9, 30.05, 48.3, 30.35]);
    }
  }, [drawing, props.map]);

  return (
    <div className="space-y-3 overflow-y-auto p-3">
      <Card>
        <div className="mb-2 flex items-center gap-2">
          <span className="text-sm font-medium">1 · Draw ROI</span>
          {drawing && <Badge tone="warn">click vertices on the map</Badge>}
        </div>
        <div className="flex gap-2">
          {!drawing ? (
            <Button variant="ghost" onClick={() => dispatch({ type: "draw-start" })}>
              Start drawing
            </Button>
          ) : (
            <>
              <Input
                value={roiName}
                onChange={setRoiName}
                placeholder="ROI name"
                className="w-40"
              />
              <Button onClick={() => void saveRoi()} disabled={(state.drawPoints?.length ?? 0) < 3}>
                Save ROI ({state.drawPoints?.length ?? 0} pts)
              </Button>
            </>
          )}
        </div>
      </Card>

      <Card>
        <div className="mb-2 text-sm font-medium">ROIs</div>
        <div className="space-y-1">
          {state.rois.length === 0 && <p className="text-xs text-neutral-500">none yet</p>}
          {state.rois.map((roi) => (
            <div key={roi.id} className="flex items-center gap-2 text-sm">
              <Badge tone={roi.id === selectedRoiId ? "ok" : "info"}>{roi.name}</Badge>
              <span className="text-xs text-neutral-500">{roi.id}</span>
              <Button
                variant="danger"
                className="ms-auto px-2 py-0.5 text-xs"
                onClick={() => void api.deleteRoi(roi.id).then(refresh)}
              >
                delete
              </Button>
            </div>
          ))}
        </div>
      </Card>

      <Card>
        <div className="mb-2 text-sm font-medium">2 · Search scenes</div>
        <div className="flex flex-wrap items-center gap-2">
          <label className="text-[10px] text-neutral-400">Area of interest
            <select
              aria-label="Selected AOI"
              value={selectedRoiId}
              onChange={(event) => setSelectedRoiId(event.target.value)}
              disabled={state.rois.length === 0 || searching}
              className="mt-1 block rounded-md border border-neutral-700 bg-neutral-900 px-2 py-1.5 text-xs"
            >
              <option value="">Select ROI</option>
              {state.rois.map((roi) => <option key={roi.id} value={roi.id}>{roi.name}</option>)}
            </select>
          </label>
          <select
            value={sensor}
            onChange={(e) => setSensor(e.target.value)}
            className="rounded-md border border-neutral-700 bg-neutral-900 px-2 py-1.5 text-sm"
          >
            {["landsat", "sentinel-2", "sentinel-1", "sentinel-1-rtc", "hls-l30", "hls-s30"].map((s) => (
              <option key={s} value={s}>{s}</option>
            ))}
          </select>
          <label className="text-[10px] text-neutral-400">From
            <Input type="date" value={dateFrom} onChange={setDateFrom} className="w-36" />
          </label>
          <label className="text-[10px] text-neutral-400">To
            <Input type="date" value={dateTo} onChange={setDateTo} className="w-36" />
          </label>
          <Button onClick={() => void runSearch()} disabled={searching}>
            {searching ? <Spinner /> : "Search"}
          </Button>
        </div>
        <div className="mt-3 rounded border border-neutral-800/70 bg-neutral-950/50 p-2">
          <div className="mb-1 text-[10px] font-medium text-neutral-300">Effective query</div>
          <div className="grid grid-cols-2 gap-x-3 gap-y-1 text-[10px] text-neutral-500">
            <span>AOI: {state.rois.find((roi) => roi.id === selectedRoiId)?.name ?? "Not selected"}</span>
            <span>Sensor: {sensor}</span>
            <span>Dates: {dateFrom} → {dateTo}</span>
            <span>Cloud cover: ≤ {maxCloudCover}%</span>
          </div>
          <p className="mt-1 text-[10px] text-neutral-600">Cloud cover is a local preview filter; the AOI, sensor and date range are sent to the catalog search.</p>
        </div>
        {scenes.length > 0 && (
          <div className="mt-3 rounded border border-neutral-800 p-2">
            <div className="flex items-center justify-between text-xs">
              <span className="font-medium">Acquisition preview</span>
              <span className="text-neutral-400">{filteredScenes.length} / {scenes.length} scenes</span>
            </div>
            <label className="mt-2 block text-[10px] text-neutral-400">
              Maximum cloud cover · {maxCloudCover}%
              <input aria-label="Maximum cloud cover" type="range" min="0" max="100" step="5" value={maxCloudCover} onChange={(event) => setMaxCloudCover(Number(event.target.value))} className="mt-1 w-full" />
            </label>
            <p className="mt-1 text-[10px] text-neutral-500">Cloud filtering is applied to this preview; the catalog search uses the selected AOI, sensor and date range.</p>
          </div>
        )}
        <div className="mt-3 space-y-1">
          {filteredScenes.map((scene) => {
            const job = downloads[scene.scene_id];
            const registered = state.scenes.find((s) => s.scene_id === scene.scene_id);
            return (
              <div key={scene.scene_id} className="flex items-center gap-2 text-xs">
                <span className="font-mono">{scene.scene_id}</span>
                <span className="text-neutral-500">{scene.date}</span>
                {scene.cloud_cover !== null && (
                  <Badge tone={scene.cloud_cover < 30 ? "ok" : "warn"}>
                    cloud {scene.cloud_cover}%
                  </Badge>
                )}
                {registered ? (
                  <Button
                    variant={state.layers.some((l) => l.sceneRowId === registered.id) ? "primary" : "ghost"}
                    className="ms-auto px-2 py-0.5 text-xs"
                    onClick={() => toggleLayer(registered.id, scene.scene_id)}
                  >
                    {state.layers.some((l) => l.sceneRowId === registered.id) ? "layer on" : "layer off"}
                  </Button>
                ) : job ? (
                  <span className="ms-auto flex items-center gap-1">
                    {job.status === "running" && <Spinner />}
                    <Badge tone={job.status === "succeeded" ? "ok" : job.status === "failed" ? "bad" : "info"}>
                      {job.status} {job.progress ? `${Math.round(job.progress * 100)}%` : ""}
                    </Badge>
                  </span>
                ) : (
                  <Button variant="ghost" className="ms-auto px-2 py-0.5 text-xs" onClick={() => void download(scene)}>
                    download
                  </Button>
                )}
              </div>
            );
          })}
        </div>
      </Card>

      {error && <p className="text-xs text-red-400">{error}</p>}
    </div>
  );
}
