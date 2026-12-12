import { useEffect, useState } from "react";
import { api, ApiError } from "../lib/api";
import { Badge, Button, Card, Input } from "../components/ui";
import type { MapHandle } from "../components/MapCanvas";
import type { Layer } from "../lib/types";
import { useStore } from "../lib/store";

function message(error: unknown): string {
  return error instanceof ApiError ? `${error.code}: ${error.message}` : String(error);
}

type StyleDraft = {
  renderer: "singleband" | "rgb";
  opacity: number;
  palette: string;
  min: string;
  max: string;
  rgbBands: [string, string, string];
};

export function LayersView(props: { map: MapHandle | null }) {
  const { state, dispatch } = useStore();
  const [layers, setLayers] = useState<Layer[]>([]);
  const [drafts, setDrafts] = useState<Record<string, StyleDraft>>({});
  const [editingId, setEditingId] = useState<string | null>(null);
  const [nameDraft, setNameDraft] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  async function reload() {
    try {
      setLayers(await api.listLayers());
      setError(null);
    } catch (cause) {
      setError(message(cause));
    }
  }

  useEffect(() => { void reload(); }, []);

  function styleDraft(layer: Layer): StyleDraft {
    return drafts[layer.id] ?? {
      renderer: layer.style.renderer === "rgb" ? "rgb" : "singleband",
      opacity: typeof layer.style.opacity === "number" ? layer.style.opacity : 1,
      palette: typeof layer.style.palette === "string" ? layer.style.palette : "grayscale",
      min: typeof layer.style.min === "number" ? String(layer.style.min) : "",
      max: typeof layer.style.max === "number" ? String(layer.style.max) : "",
      rgbBands: (() => {
        const available = layers.filter((item) => item.scene_row_id && item.scene_row_id === layer.scene_row_id).map((item) => item.band);
        const existing = Array.isArray(layer.style.rgb_bands) ? layer.style.rgb_bands : [];
        const defaults = ["red", "green", "blue"].map((preferred, index) => available.includes(preferred) ? preferred : available[index] ?? "");
        return (existing.length === 3 ? existing : defaults) as [string, string, string];
      })(),
    };
  }

  async function saveStyle(layer: Layer) {
    const draft = styleDraft(layer);
    setBusyId(layer.id);
    setError(null);
    try {
      let style: Record<string, unknown>;
      if (draft.renderer === "rgb") {
        const available = layers.filter((item) => item.scene_row_id && item.scene_row_id === layer.scene_row_id).map((item) => item.band);
        if (!layer.scene_row_id || draft.rgbBands.some((band) => !available.includes(band)) || new Set(draft.rgbBands).size !== 3) {
          throw new Error("Choose three distinct bands from the same source scene.");
        }
        style = { renderer: "rgb", opacity: draft.opacity, rgb_bands: draft.rgbBands };
      } else {
        const hasMin = draft.min.trim() !== "";
        const hasMax = draft.max.trim() !== "";
        if (hasMin !== hasMax) throw new Error("Set both stretch minimum and maximum, or leave both blank.");
        style = { ...layer.style, renderer: "singleband", opacity: draft.opacity, palette: draft.palette };
        delete style.rgb_bands;
        if (hasMin && hasMax) {
          const low = Number(draft.min);
          const high = Number(draft.max);
          if (!Number.isFinite(low) || !Number.isFinite(high) || low >= high) {
            throw new Error("Stretch minimum must be finite and lower than maximum.");
          }
          style.min = low;
          style.max = high;
        } else {
          delete style.min;
          delete style.max;
        }
      }
      await api.updateLayerStyle(layer.id, style);
      setLayers((current) => current.map((item) => item.id === layer.id ? { ...item, style } : item));
      dispatch({ type: "layer-style-updated" });
    } catch (cause) {
      setError(message(cause));
    } finally {
      setBusyId(null);
    }
  }

  async function zoomTo(layer: Layer) {
    setBusyId(layer.id);
    setError(null);
    try {
      const result = await api.layerBounds(layer.id);
      props.map?.fitBounds(result.bounds);
    } catch (cause) {
      setError(message(cause));
    } finally {
      setBusyId(null);
    }
  }

  async function saveName(layer: Layer) {
    setBusyId(layer.id);
    try {
      const result = await api.renameLayer(layer.id, nameDraft);
      setLayers((current) => current.map((item) => item.id === layer.id ? { ...item, name: result.name } : item));
      setEditingId(null);
    } catch (cause) {
      setError(message(cause));
    } finally {
      setBusyId(null);
    }
  }

  async function remove(layer: Layer) {
    if (!window.confirm(`Remove layer “${layer.name}” from this workspace? Source files are kept.`)) return;
    setBusyId(layer.id);
    try {
      await api.deleteLayer(layer.id);
      dispatch({ type: "remove-visible-layer", layerId: layer.id });
      setLayers((current) => current.filter((item) => item.id !== layer.id));
    } catch (cause) {
      setError(message(cause));
    } finally {
      setBusyId(null);
    }
  }

  function move(layerId: string, direction: -1 | 1) {
    const current = [...state.visibleLayerIds];
    const index = current.indexOf(layerId);
    // MapLibre appends layers at the top; a larger index is visually higher.
    const next = index - direction;
    if (index < 0 || next < 0 || next >= current.length) return;
    [current[index], current[next]] = [current[next], current[index]];
    dispatch({ type: "reorder-visible-layers", ids: current });
  }

  return (
    <div className="space-y-3 p-3">
      <Card>
        <div className="mb-2 flex items-center justify-between">
          <span className="text-sm font-medium">Layer Manager</span>
          <div className="flex items-center gap-2">
            <Badge>{layers.length} layers</Badge>
            <Button variant="ghost" className="px-2 py-1 text-xs" onClick={() => void reload()}>Refresh</Button>
          </div>
        </div>
        <p className="mb-3 text-xs text-neutral-500">Visibility, draw order, opacity, palette and source metadata. Style changes never modify source pixels.</p>
        {layers.length === 0 && <p className="text-xs text-neutral-500">No registered raster layers yet.</p>}
        <div className="space-y-2">
          {layers.map((layer) => {
            const visible = state.visibleLayerIds.includes(layer.id);
            const draft = styleDraft(layer);
            return (
              <div key={layer.id} className="rounded border border-neutral-800 p-2">
                <div className="flex items-center gap-2">
                  <input
                    aria-label={`Show ${layer.name}`}
                    type="checkbox"
                    checked={visible}
                    onChange={(event) => dispatch({ type: "set-layer-visible", layerId: layer.id, visible: event.target.checked })}
                  />
                  {editingId === layer.id ? (
                    <>
                      <Input value={nameDraft} onChange={setNameDraft} className="min-w-0 flex-1" />
                      <Button className="px-2 py-1 text-xs" disabled={busyId === layer.id} onClick={() => void saveName(layer)}>Save</Button>
                      <Button variant="ghost" className="px-2 py-1 text-xs" onClick={() => setEditingId(null)}>Cancel</Button>
                    </>
                  ) : (
                    <>
                      <span className="min-w-0 flex-1 truncate text-xs font-medium">{layer.name}</span>
                      <Badge>{layer.band}</Badge>
                    </>
                  )}
                </div>
                <div className="mt-1 ps-6 text-[10px] text-neutral-500">
                  {layer.sensor ?? "unknown sensor"} · {layer.acquired_at ?? "undated"} · {layer.crs ?? "CRS unknown"} · {layer.width}×{layer.height}
                </div>
                <div className="mt-2 flex flex-wrap items-center gap-1 ps-6">
                  <Button variant="ghost" className="px-2 py-1 text-[10px]" disabled={busyId === layer.id} onClick={() => void zoomTo(layer)}>Zoom to</Button>
                  <Button variant="ghost" className="px-2 py-1 text-[10px]" onClick={() => { setEditingId(layer.id); setNameDraft(layer.name); }}>Rename</Button>
                  <Button variant="ghost" className="px-2 py-1 text-[10px]" disabled={!visible || state.visibleLayerIds.indexOf(layer.id) === state.visibleLayerIds.length - 1} onClick={() => move(layer.id, -1)}>Up</Button>
                  <Button variant="ghost" className="px-2 py-1 text-[10px]" disabled={!visible || state.visibleLayerIds.indexOf(layer.id) === 0} onClick={() => move(layer.id, 1)}>Down</Button>
                  <Button variant="danger" className="px-2 py-1 text-[10px]" disabled={busyId === layer.id} onClick={() => void remove(layer)}>Remove</Button>
                </div>
                <div className="mt-2 grid grid-cols-[1fr_auto] items-center gap-2 ps-6">
                  <label className="text-[10px] text-neutral-400">
                    Opacity · {Math.round(draft.opacity * 100)}%
                    <input
                      aria-label={`Opacity ${layer.name}`}
                      type="range" min="0" max="1" step="0.05"
                      value={draft.opacity}
                      onChange={(event) => setDrafts((current) => ({ ...current, [layer.id]: { ...draft, opacity: Number(event.target.value) } }))}
                      className="mt-1 block w-full"
                    />
                  </label>
                  <label className="text-[10px] text-neutral-400">
                    Renderer
                    <select
                      aria-label={`Renderer ${layer.name}`}
                      value={draft.renderer}
                      onChange={(event) => setDrafts((current) => ({ ...current, [layer.id]: { ...draft, renderer: event.target.value as StyleDraft["renderer"] } }))}
                      className="mt-1 block rounded border border-neutral-700 bg-neutral-900 p-1 text-xs"
                    >
                      <option value="singleband">Single band</option>
                      <option value="rgb" disabled={!layer.scene_row_id || layers.filter((item) => item.scene_row_id === layer.scene_row_id).length < 3}>RGB composite</option>
                    </select>
                  </label>
                  {draft.renderer === "singleband" ? (
                    <>
                      <label className="text-[10px] text-neutral-400">
                        Palette
                        <select
                          aria-label={`Palette ${layer.name}`}
                          value={draft.palette}
                          onChange={(event) => setDrafts((current) => ({ ...current, [layer.id]: { ...draft, palette: event.target.value } }))}
                          className="mt-1 block rounded border border-neutral-700 bg-neutral-900 p-1 text-xs"
                        >
                          {["grayscale", "viridis", "rdylgn", "spectral", "magma"].map((palette) => <option key={palette}>{palette}</option>)}
                        </select>
                      </label>
                    </>
                  ) : null}
                </div>
                {draft.renderer === "singleband" ? (
                  <div className="mt-2 grid grid-cols-2 gap-2 ps-6">
                    <label className="text-[10px] text-neutral-400">Stretch min
                      <Input value={draft.min} onChange={(value) => setDrafts((current) => ({ ...current, [layer.id]: { ...draft, min: value } }))} placeholder="Auto" />
                    </label>
                    <label className="text-[10px] text-neutral-400">Stretch max
                      <Input value={draft.max} onChange={(value) => setDrafts((current) => ({ ...current, [layer.id]: { ...draft, max: value } }))} placeholder="Auto" />
                    </label>
                  </div>
                ) : (
                  <div className="mt-2 grid grid-cols-3 gap-2 ps-6">
                    {(["Red", "Green", "Blue"] as const).map((channel, index) => {
                      const available = [...new Set(layers.filter((item) => item.scene_row_id && item.scene_row_id === layer.scene_row_id).map((item) => item.band))];
                      return (
                        <label key={channel} className="text-[10px] text-neutral-400">{channel} band
                          <select
                            aria-label={`${channel} band ${layer.name}`}
                            value={draft.rgbBands[index]}
                            onChange={(event) => setDrafts((current) => {
                              const rgbBands = [...draft.rgbBands] as [string, string, string];
                              rgbBands[index] = event.target.value;
                              return { ...current, [layer.id]: { ...draft, rgbBands } };
                            })}
                            className="mt-1 block w-full rounded border border-neutral-700 bg-neutral-900 p-1 text-xs"
                          >
                            {available.map((band) => <option key={band}>{band}</option>)}
                          </select>
                        </label>
                      );
                    })}
                  </div>
                )}
                <div className="mt-2 flex justify-end">
                  <Button className="px-2 py-1 text-[10px]" disabled={busyId === layer.id} onClick={() => void saveStyle(layer)}>Save style</Button>
                </div>
              </div>
            );
          })}
        </div>
      </Card>
      {error && <p role="alert" className="text-xs text-red-400">{error}</p>}
    </div>
  );
}
