import { useEffect, useState } from "react";
import { api, ApiError } from "../lib/api";
import { Badge, Button, Card, Input, Spinner } from "../components/ui";
import type { Job, Layer, Roi } from "../lib/types";

function errorMessage(error: unknown): string {
  return error instanceof ApiError
    ? `${error.code}: ${error.message}`
    : String(error);
}

async function waitForJob(jobId: string): Promise<Job> {
  for (let attempt = 0; attempt < 180; attempt += 1) {
    const job = await api.getJob(jobId);
    if (["succeeded", "failed", "cancelled"].includes(job.status)) return job;
    await new Promise((resolve) => window.setTimeout(resolve, 750));
  }
  throw new Error("Analysis timed out. Check the Jobs API for its final status.");
}


type Observation = {
  layer_id: string;
  date: string | null;
  sensor: string | null;
  band: string;
  value: number | null;
  valid_pixels: number;
};

const SERIES_COLORS = ["#34d399", "#60a5fa", "#fbbf24", "#c084fc", "#fb7185", "#22d3ee"];

function exportTimeSeries(observations: Observation[]) {
  const columns = ["date", "layer_id", "sensor", "band", "value", "valid_pixels"];
  const escape = (value: unknown) => {
    const text = value == null ? "" : String(value);
    return /[",\n]/.test(text) ? '"' + text.replace(/"/g, '""') + '"' : text;
  };
  const csv = [columns.join(","), ...observations.map((item) =>
    columns.map((key) => escape(item[key as keyof Observation])).join(","),
  )].join("\n");
  const url = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = "geomindlite-time-series.csv";
  anchor.click();
  URL.revokeObjectURL(url);
}

function TimeSeriesChart({ observations }: { observations: Observation[] }) {
  const dates = [...new Set(observations.map((item) => item.date ?? "Undated"))].sort();
  const bands = [...new Set(observations.map((item) => item.band))];
  const values = observations.flatMap((item) => item.value == null ? [] : [item.value]);
  if (values.length === 0) return <p className="text-xs text-neutral-500">No valid observations to plot.</p>;
  const minimum = Math.min(...values);
  const maximum = Math.max(...values);
  const range = maximum - minimum || 1;
  const x = (date: string) => 28 + (dates.indexOf(date) / Math.max(1, dates.length - 1)) * 264;
  const y = (value: number) => 112 - ((value - minimum) / range) * 88;
  return (
    <div className="space-y-2">
      <svg viewBox="0 0 320 144" role="img" aria-label="Time-series observations by band" className="w-full">
        <line x1="28" y1="112" x2="292" y2="112" stroke="#525252" strokeWidth="1" />
        <line x1="28" y1="24" x2="28" y2="112" stroke="#525252" strokeWidth="1" />
        <text x="24" y="17" textAnchor="end" fill="#a3a3a3" fontSize="8">{maximum.toFixed(3)}</text>
        <text x="24" y="124" textAnchor="end" fill="#a3a3a3" fontSize="8">{minimum.toFixed(3)}</text>
        {dates.map((date, index) => (
          <text key={date} x={x(date)} y="130" textAnchor={index === 0 ? "start" : index === dates.length - 1 ? "end" : "middle"} fill="#a3a3a3" fontSize="7">
            {date === "Undated" ? date : date.slice(5, 10)}
          </text>
        ))}
        {bands.map((band, index) => {
          const points = observations.filter((item) => item.band === band);
          const segments: string[] = [];
          let current = "";
          for (const point of points) {
            if (point.value == null) {
              if (current) segments.push(current);
              current = "";
            } else {
              current += (current ? " L" : "M") + " " + x(point.date ?? "Undated") + " " + y(point.value);
            }
          }
          if (current) segments.push(current);
          return <g key={band}>
            {segments.map((path, segment) => <path key={segment} d={path} fill="none" stroke={SERIES_COLORS[index % SERIES_COLORS.length]} strokeWidth="2" />)}
            {points.filter((point) => point.value != null).map((point) => (
              <circle key={point.layer_id} cx={x(point.date ?? "Undated")} cy={y(point.value!)} r="2.5" fill={SERIES_COLORS[index % SERIES_COLORS.length]} />
            ))}
          </g>;
        })}
      </svg>
      <div className="flex flex-wrap gap-3 text-[10px] text-neutral-400">
        {bands.map((band, index) => <span key={band} className="flex items-center gap-1">
          <span className="inline-block h-2 w-2 rounded-full" style={{ backgroundColor: SERIES_COLORS[index % SERIES_COLORS.length] }} />
          {band}
        </span>)}
      </div>
    </div>
  );
}

export function AnalysisView() {
  const [layers, setLayers] = useState<Layer[]>([]);
  const [rois, setRois] = useState<Roi[]>([]);
  const [selected, setSelected] = useState<string[]>([]);
  const [roiId, setRoiId] = useState("");
  const [index, setIndex] = useState<"ndvi" | "savi" | "evi">("ndvi");
  const [redId, setRedId] = useState("");
  const [nirId, setNirId] = useState("");
  const [blueId, setBlueId] = useState("");
  const [soilFactor, setSoilFactor] = useState("0.5");
  const [target, setTarget] = useState<"point" | "roi">("point");
  const [longitude, setLongitude] = useState("48");
  const [latitude, setLatitude] = useState("30");
  const [result, setResult] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void Promise.all([api.listLayers(), api.listRois()])
      .then(([nextLayers, nextRois]) => {
        setLayers(nextLayers);
        setRois(nextRois);
        setSelected(nextLayers.slice(0, 2).map((layer) => layer.id));
        setRedId(nextLayers.find((layer) => layer.band === "red")?.id ?? "");
        setNirId(nextLayers.find((layer) => layer.band === "nir")?.id ?? "");
        setBlueId(nextLayers.find((layer) => layer.band === "blue")?.id ?? "");
      })
      .catch((cause) => setError(errorMessage(cause)));
  }, []);

  async function run(start: () => Promise<{ job_id: string }>) {
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      const queued = await start();
      const job = await waitForJob(queued.job_id);
      if (job.status !== "succeeded") {
        throw new Error(job.error_code ?? `Analysis ${job.status}`);
      }
      setResult(job.result ?? {});
    } catch (cause) {
      setError(errorMessage(cause));
    } finally {
      setBusy(false);
    }
  }

  const validPoint =
    Number.isFinite(Number(longitude)) &&
    Number.isFinite(Number(latitude)) &&
    Number(longitude) >= -180 &&
    Number(longitude) <= 180 &&
    Number(latitude) >= -90 &&
    Number(latitude) <= 90;

  return (
    <div className="space-y-3 p-3">
      <Card>
        <div className="mb-2 flex items-center justify-between">
          <div className="text-sm font-medium">Raster layers</div>
          <Badge>{layers.length}</Badge>
        </div>
        {layers.length === 0 ? (
          <p className="text-xs text-neutral-500">
            Acquire a scene or ingest GeoTIFF data to register raster layers.
          </p>
        ) : (
          <div className="max-h-44 space-y-1 overflow-y-auto">
            {layers.map((layer) => (
              <label key={layer.id} className="flex cursor-pointer items-center gap-2 py-1 text-xs">
                <input
                  type="checkbox"
                  checked={selected.includes(layer.id)}
                  onChange={(event) =>
                    setSelected((current) =>
                      event.target.checked
                        ? [...current, layer.id]
                        : current.filter((id) => id !== layer.id),
                    )
                  }
                />
                <span className="min-w-0 flex-1 truncate">{layer.name}</span>
                <Badge>{layer.band}</Badge>
                <span className="text-neutral-500">{layer.acquired_at ?? "undated"}</span>
              </label>
            ))}
          </div>
        )}
      </Card>

      <Card>
        <div className="mb-2 text-sm font-medium">Multi-layer statistics</div>
        <label className="mb-1 block text-xs text-neutral-400">Optional ROI</label>
        <select
          value={roiId}
          onChange={(event) => setRoiId(event.target.value)}
          className="mb-2 w-full rounded border border-neutral-700 bg-neutral-900 p-2 text-sm"
        >
          <option value="">Entire raster extent</option>
          {rois.map((roi) => (
            <option key={roi.id} value={roi.id}>{roi.name}</option>
          ))}
        </select>
        <Button
          disabled={busy || selected.length === 0}
          onClick={() => void run(() => api.layerStatistics(selected, roiId || undefined))}
        >
          {busy ? <Spinner /> : "Calculate statistics"}
        </Button>
      </Card>

      <Card>
        <div className="mb-2 text-sm font-medium">Spectral index calculator</div>
        <select
          value={index}
          onChange={(event) => setIndex(event.target.value as typeof index)}
          className="mb-2 w-full rounded border border-neutral-700 bg-neutral-900 p-2 text-sm"
        >
          <option value="ndvi">NDVI</option>
          <option value="savi">SAVI</option>
          <option value="evi">EVI</option>
        </select>
        <label className="text-xs text-neutral-400">Red band</label>
        <select value={redId} onChange={(event) => setRedId(event.target.value)} className="mb-2 w-full rounded border border-neutral-700 bg-neutral-900 p-2 text-sm">
          <option value="">Select red layer</option>
          {layers.map((layer) => <option key={layer.id} value={layer.id}>{layer.name} ({layer.band})</option>)}
        </select>
        <label className="text-xs text-neutral-400">NIR band</label>
        <select value={nirId} onChange={(event) => setNirId(event.target.value)} className="mb-2 w-full rounded border border-neutral-700 bg-neutral-900 p-2 text-sm">
          <option value="">Select NIR layer</option>
          {layers.map((layer) => <option key={layer.id} value={layer.id}>{layer.name} ({layer.band})</option>)}
        </select>
        {index === "evi" && (
          <>
            <label className="text-xs text-neutral-400">Blue band</label>
            <select value={blueId} onChange={(event) => setBlueId(event.target.value)} className="mb-2 w-full rounded border border-neutral-700 bg-neutral-900 p-2 text-sm">
              <option value="">Select blue layer</option>
              {layers.map((layer) => <option key={layer.id} value={layer.id}>{layer.name} ({layer.band})</option>)}
            </select>
          </>
        )}
        {index === "savi" && <Input value={soilFactor} onChange={setSoilFactor} placeholder="Soil factor (0–1)" />}
        <Button
          disabled={busy || !redId || !nirId || (index === "evi" && !blueId) ||
            (index === "savi" && (!Number.isFinite(Number(soilFactor)) || Number(soilFactor) < 0 || Number(soilFactor) > 1))}
          onClick={() => void run(() => api.calculateIndex({
            index,
            red_layer_id: redId,
            nir_layer_id: nirId,
            ...(index === "evi" ? { blue_layer_id: blueId } : {}),
            ...(index === "savi" ? { soil_factor: Number(soilFactor) } : {}),
          }))}
        >
          Create {index.toUpperCase()} layer
        </Button>
      </Card>

      <Card>
        <div className="mb-2 text-sm font-medium">Time-series extraction</div>
        <select value={target} onChange={(event) => setTarget(event.target.value as typeof target)} className="mb-2 w-full rounded border border-neutral-700 bg-neutral-900 p-2 text-sm">
          <option value="point">WGS84 point</option>
          <option value="roi">ROI mean</option>
        </select>
        {target === "point" ? (
          <div className="mb-2 grid grid-cols-2 gap-2">
            <Input value={longitude} onChange={setLongitude} placeholder="Longitude" />
            <Input value={latitude} onChange={setLatitude} placeholder="Latitude" />
          </div>
        ) : (
          <select value={roiId} onChange={(event) => setRoiId(event.target.value)} className="mb-2 w-full rounded border border-neutral-700 bg-neutral-900 p-2 text-sm">
            <option value="">Select ROI</option>
            {rois.map((roi) => <option key={roi.id} value={roi.id}>{roi.name}</option>)}
          </select>
        )}
        <Button
          disabled={busy || selected.length === 0 || (target === "point" && !validPoint) || (target === "roi" && !roiId)}
          onClick={() => void run(() => api.layerTimeSeries(
            selected,
            target === "point"
              ? { point: [Number(longitude), Number(latitude)] }
              : { roi_id: roiId },
          ))}
        >
          Extract time series
        </Button>
      </Card>

      {error && <p role="alert" className="text-xs text-red-400">{error}</p>}
      {result !== null && (
        <Card>
          <div className="mb-2 text-sm font-medium">Analysis result</div>
          {Array.isArray((result as { results?: unknown[] }).results) && (
            <div className="mb-2 space-y-2">
              {((result as { results: Array<Record<string, unknown>> }).results).map((item, index) => (
                <div key={String(item.layer_id ?? index)} className="rounded border border-neutral-800 p-2 text-xs">
                  <div className="mb-1 font-medium">{String(item.name ?? item.layer_id ?? "Layer")}</div>
                  <div className="grid grid-cols-2 gap-1 text-neutral-400">
                    {["count", "min", "max", "mean", "std", "p50"].map((key) => (
                      <span key={key}>{key}: {String(item[key] ?? "—")}</span>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          )}
          {Array.isArray((result as { observations?: unknown[] }).observations) && (() => {
            const observations = (result as { observations: Observation[] }).observations;
            return (
            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-xs text-neutral-400">{observations.length} observations · {(result as { missing_observations?: number }).missing_observations ?? 0} missing</span>
                <Button variant="secondary" onClick={() => exportTimeSeries(observations)}>Export CSV</Button>
              </div>
              <TimeSeriesChart observations={observations} />
              <div className="max-h-52 overflow-y-auto">
              <table className="w-full text-left text-xs">
                <thead><tr className="text-neutral-500"><th className="py-1">Date</th><th>Band</th><th>Value</th><th>Valid</th></tr></thead>
                <tbody>
                  {((result as { observations: Array<Record<string, unknown>> }).observations).map((item, index) => (
                    <tr key={String(item.layer_id ?? index)} className="border-t border-neutral-800">
                      <td className="py-1">{String(item.date ?? "—")}</td>
                      <td>{String(item.band ?? "—")}</td>
                      <td>{item.value == null ? "NoData" : Number(item.value).toFixed(4)}</td>
                      <td>{String(item.valid_pixels ?? "—")}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              </div>
            </div>
            );
          })()}
          <details className="mt-2">
            <summary className="cursor-pointer text-xs text-neutral-500">Raw JSON</summary>
            <pre className="mt-2 max-h-48 overflow-auto whitespace-pre-wrap text-[10px]">{JSON.stringify(result, null, 2)}</pre>
          </details>
        </Card>
      )}
    </div>
  );
}
