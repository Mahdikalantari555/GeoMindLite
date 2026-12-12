import { useEffect, useState } from "react";
import { api, ApiError } from "../lib/api";
import { Badge, Button, Card, Input, Spinner } from "../components/ui";
import type { Layer, Roi, SkillDefinition, SkillRun, UserSkill } from "../lib/types";

type SkillAction = SkillDefinition["steps"][number]["action"];
type SkillStep = SkillDefinition["steps"][number];

const stepLabels: Record<SkillAction, string> = {
  statistics: "Calculate raster statistics",
  time_series: "Extract a time series",
  calculate_index: "Calculate a spectral index",
  set_style: "Update a layer style",
};

const palettes = ["grayscale", "viridis", "rdylgn", "spectral", "magma"];

function message(error: unknown): string {
  return error instanceof ApiError ? `${error.code}: ${error.message}` : String(error);
}

function parseDraft(raw: string): SkillDefinition | null {
  try {
    const value = JSON.parse(raw) as Partial<SkillDefinition>;
    if (
      value.schema_version !== 1
      || typeof value.name !== "string"
      || typeof value.description !== "string"
      || !Array.isArray(value.steps)
      || value.steps.length > 10
      || !value.steps.every((step) =>
        step !== null
        && typeof step === "object"
        && ["statistics", "time_series", "calculate_index", "set_style"].includes(String((step as SkillStep).action))
        && (step as SkillStep).params !== null
        && typeof (step as SkillStep).params === "object"
        && !Array.isArray((step as SkillStep).params)
      )
    ) return null;
    return value as SkillDefinition;
  } catch {
    return null;
  }
}

function selectedLayers(value: unknown): string[] {
  return Array.isArray(value) ? value.filter((item): item is string => typeof item === "string") : [];
}

function textParam(value: unknown): string {
  return typeof value === "string" ? value : "";
}

function numberParam(value: unknown, fallback: number): number {
  return typeof value === "number" && Number.isFinite(value) ? value : fallback;
}

export function SkillsView() {
  const [skills, setSkills] = useState<UserSkill[]>([]);
  const [layers, setLayers] = useState<Layer[]>([]);
  const [rois, setRois] = useState<Roi[]>([]);
  const [id, setId] = useState("");
  const [runs, setRuns] = useState<SkillRun[]>([]);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [draft, setDraft] = useState("");
  const [model, setModel] = useState("");
  const [newAction, setNewAction] = useState<SkillAction>("statistics");
  const [pointDrafts, setPointDrafts] = useState<Record<number, string>>({});
  const [validated, setValidated] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState("");

  async function refresh() {
    const [nextSkills, nextLayers, nextRois] = await Promise.all([
      api.listSkills(),
      api.listLayers(),
      api.listRois(),
    ]);
    setSkills(nextSkills);
    setLayers(nextLayers);
    setRois(nextRois);
    if (!id && nextSkills[0]) setId(nextSkills[0].id);
  }

  useEffect(() => {
    void refresh().catch((cause) => setError(message(cause)));
  }, []);

  useEffect(() => {
    if (id) void api.skillRuns(id).then(setRuns).catch((cause) => setError(message(cause)));
    else setRuns([]);
  }, [id]);

  function updateDefinition(transform: (definition: SkillDefinition) => SkillDefinition) {
    const current = parseDraft(draft);
    if (!current) return;
    setDraft(JSON.stringify(transform(current), null, 2));
    setValidated(false);
  }

  function updateStep(index: number, transform: (step: SkillStep) => SkillStep) {
    updateDefinition((definition) => ({
      ...definition,
      steps: definition.steps.map((step, stepIndex) => stepIndex === index ? transform(step) : step),
    }));
  }

  function setParam(index: number, key: string, value: unknown) {
    updateStep(index, (step) => {
      const params = { ...step.params };
      if (value === undefined || value === null || value === "") delete params[key];
      else params[key] = value;
      return { ...step, params };
    });
  }

  function defaultStep(action: SkillAction): SkillStep {
    const firstLayer = layers[0]?.id ?? "";
    const red = layers.find((layer) => layer.band.toLowerCase().includes("red"))?.id ?? firstLayer;
    const nir = layers.find((layer) => /nir|near.?infrared/i.test(layer.band))?.id ?? firstLayer;
    switch (action) {
      case "statistics":
        return { action, params: { layer_ids: firstLayer ? [firstLayer] : [] } };
      case "time_series":
        return {
          action,
          params: {
            layer_ids: firstLayer ? [firstLayer] : [],
            ...(rois[0] ? { roi_id: rois[0].id } : { point: [0, 0] }),
          },
        };
      case "calculate_index":
        return { action, params: { index: "ndvi", red_layer_id: red, nir_layer_id: nir, soil_factor: 0.5 } };
      case "set_style":
        return { action, params: { layer_id: firstLayer, style: { renderer: "singleband", palette: "viridis", opacity: 1 } } };
    }
  }

  function addStep() {
    updateDefinition((definition) => ({
      ...definition,
      steps: [...definition.steps, defaultStep(newAction)],
    }));
  }

  function moveStep(index: number, direction: -1 | 1) {
    updateDefinition((definition) => {
      const next = [...definition.steps];
      const target = index + direction;
      if (target < 0 || target >= next.length) return definition;
      [next[index], next[target]] = [next[target], next[index]];
      return { ...definition, steps: next };
    });
    setPointDrafts({});
  }

  async function generate() {
    setBusy(true);
    setError(null);
    setNotice("");
    try {
      const result = await api.draftSkill(description.trim(), name.trim() || undefined);
      setDraft(JSON.stringify(result.definition, null, 2));
      setValidated(false);
      setModel(result.model);
      setNotice("Review and edit each step before saving.");
    } catch (cause) {
      setError(message(cause));
    } finally {
      setBusy(false);
    }
  }

  async function validateDraft() {
    const definition = parseDraft(draft);
    if (!definition) {
      setError("The workflow definition is invalid.");
      return;
    }
    setBusy(true);
    setError(null);
    setNotice("");
    try {
      const result = await api.validateSkill(definition);
      setDraft(JSON.stringify(result.definition, null, 2));
      setValidated(true);
      setNotice("Draft validated. Approve it to save an executable version.");
    } catch (cause) {
      setValidated(false);
      setError(message(cause));
    } finally {
      setBusy(false);
    }
  }

  async function save() {
    const definition = parseDraft(draft);
    if (!definition || !validated) {
      setError("Validate the current draft before approving and saving it.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const saved = await api.saveSkill(definition);
      await refresh();
      setId(saved.id);
      setNotice(`Saved ${saved.name} · v${saved.version}`);
    } catch (cause) {
      setError(message(cause));
    } finally {
      setBusy(false);
    }
  }

  async function execute() {
    if (!id) return;
    setBusy(true);
    setError(null);
    try {
      const result = await api.runSkill(id);
      const job = await api.waitForJob(result.job_id);
      if (job.status !== "succeeded") throw new Error(job.error_code ?? job.status);
      setNotice(`Run completed: ${result.run_id}`);
      setRuns(await api.skillRuns(id));
    } catch (cause) {
      setError(message(cause));
    } finally {
      setBusy(false);
    }
  }

  const active = skills.find((skill) => skill.id === id);
  const preview = draft ? parseDraft(draft) : null;

  function renderStep(step: SkillStep, index: number) {
    const params = step.params;
    const layerOptions = layers.map((layer) => (
      <option key={layer.id} value={layer.id}>{layer.name} · {layer.band}</option>
    ));
    const multiLayerIds = selectedLayers(params.layer_ids);
    return (
      <li key={index} className="rounded border border-neutral-800 p-3">
        <div className="mb-3 flex items-center gap-2">
          <Badge>{index + 1}</Badge>
          <span className="min-w-0 flex-1 text-xs font-medium">{stepLabels[step.action]}</span>
          <Button variant="ghost" className="px-2 py-1 text-[10px]" disabled={index === 0} onClick={() => moveStep(index, -1)}>Up</Button>
          <Button variant="ghost" className="px-2 py-1 text-[10px]" disabled={index === (preview?.steps.length ?? 1) - 1} onClick={() => moveStep(index, 1)}>Down</Button>
          <Button variant="danger" className="px-2 py-1 text-[10px]" onClick={() => updateDefinition((definition) => ({ ...definition, steps: definition.steps.filter((_, stepIndex) => stepIndex !== index) }))}>Remove</Button>
        </div>

        <label className="mb-2 block text-[10px] text-neutral-400">Operation
          <select
            value={step.action}
            onChange={(event) => updateStep(index, () => defaultStep(event.target.value as SkillAction))}
            className="mt-1 block w-full rounded border border-neutral-700 bg-neutral-950 p-2 text-xs"
          >
            {Object.entries(stepLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
        </label>

        {(step.action === "statistics" || step.action === "time_series") && (
          <>
            <label className="mb-2 block text-[10px] text-neutral-400">Layers
              <select
                multiple
                value={multiLayerIds}
                onChange={(event) => setParam(index, "layer_ids", Array.from(event.currentTarget.selectedOptions, (option) => option.value))}
                className="mt-1 block min-h-20 w-full rounded border border-neutral-700 bg-neutral-950 p-2 text-xs"
              >
                {layerOptions}
              </select>
            </label>
            {step.action === "statistics" ? (
              <label className="block text-[10px] text-neutral-400">Optional ROI
                <select value={textParam(params.roi_id)} onChange={(event) => setParam(index, "roi_id", event.target.value)} className="mt-1 block w-full rounded border border-neutral-700 bg-neutral-950 p-2 text-xs">
                  <option value="">Whole layer extent</option>
                  {rois.map((roi) => <option key={roi.id} value={roi.id}>{roi.name}</option>)}
                </select>
              </label>
            ) : (
              <>
                <label className="mb-2 block text-[10px] text-neutral-400">Time-series target
                  <select
                    value={params.roi_id ? "roi" : "point"}
                    onChange={(event) => {
                      updateStep(index, (current) => {
                        const params = { ...current.params };
                        if (event.target.value === "roi") {
                          delete params.point;
                          params.roi_id = rois[0]?.id ?? "";
                        } else {
                          delete params.roi_id;
                          params.point = [0, 0];
                        }
                        setPointDrafts((drafts) => ({ ...drafts, [index]: "" }));
                        return { ...current, params };
                      });
                    }}
                    className="mt-1 block w-full rounded border border-neutral-700 bg-neutral-950 p-2 text-xs"
                  >
                    <option value="roi">ROI average</option>
                    <option value="point">Single WGS84 point</option>
                  </select>
                </label>
                {params.roi_id ? (
                  <label className="block text-[10px] text-neutral-400">ROI
                    <select value={textParam(params.roi_id)} onChange={(event) => setParam(index, "roi_id", event.target.value)} className="mt-1 block w-full rounded border border-neutral-700 bg-neutral-950 p-2 text-xs">
                      <option value="">Select ROI</option>
                      {rois.map((roi) => <option key={roi.id} value={roi.id}>{roi.name}</option>)}
                    </select>
                  </label>
                ) : (
                  <label className="block text-[10px] text-neutral-400">Longitude, latitude
                    <Input
                      value={pointDrafts[index] ?? (Array.isArray(params.point) ? params.point.join(", ") : "")}
                      onChange={(value) => {
                        setValidated(false);
                        setPointDrafts((current) => ({ ...current, [index]: value }));
                        const pair = value.split(",").map((part) => Number(part.trim()));
                        if (pair.length === 2 && pair.every(Number.isFinite) && pair[0] >= -180 && pair[0] <= 180 && pair[1] >= -90 && pair[1] <= 90) {
                          setParam(index, "point", pair);
                        }
                      }}
                      placeholder="e.g. 48.12, 30.21"
                    />
                  </label>
                )}
              </>
            )}
          </>
        )}

        {step.action === "calculate_index" && (
          <div className="grid grid-cols-2 gap-2">
            <label className="text-[10px] text-neutral-400">Index
              <select aria-label="Index" value={textParam(params.index) || "ndvi"} onChange={(event) => setParam(index, "index", event.target.value)} className="mt-1 block w-full rounded border border-neutral-700 bg-neutral-950 p-2 text-xs">
                {["ndvi", "savi", "evi"].map((value) => <option key={value} value={value}>{value.toUpperCase()}</option>)}
              </select>
            </label>
            {(["red_layer_id", "nir_layer_id", "blue_layer_id"] as const).filter((key) => key !== "blue_layer_id" || params.index === "evi").map((key) => (
              <label key={key} className="text-[10px] text-neutral-400">{key.replace("_layer_id", "").toUpperCase()} layer
                <select value={textParam(params[key])} onChange={(event) => setParam(index, key, event.target.value)} className="mt-1 block w-full rounded border border-neutral-700 bg-neutral-950 p-2 text-xs">
                  <option value="">Select layer</option>
                  {layerOptions}
                </select>
              </label>
            ))}
            {params.index === "savi" && (
              <label className="text-[10px] text-neutral-400">Soil factor
                <input aria-label="Soil factor" type="number" min="0" max="1" step="0.05" value={String(numberParam(params.soil_factor, 0.5))} onChange={(event) => setParam(index, "soil_factor", Number(event.target.value))} className="mt-1 block w-full rounded border border-neutral-700 bg-neutral-950 p-2 text-xs" />
              </label>
            )}
          </div>
        )}

        {step.action === "set_style" && (
          <div className="grid grid-cols-2 gap-2">
            <label className="col-span-2 text-[10px] text-neutral-400">Layer
              <select value={textParam(params.layer_id)} onChange={(event) => setParam(index, "layer_id", event.target.value)} className="mt-1 block w-full rounded border border-neutral-700 bg-neutral-950 p-2 text-xs">
                <option value="">Select layer</option>
                {layerOptions}
              </select>
            </label>
            <label className="text-[10px] text-neutral-400">Palette
              <select value={textParam((params.style as Record<string, unknown> | undefined)?.palette) || "viridis"} onChange={(event) => setParam(index, "style", { ...((params.style as Record<string, unknown> | undefined) ?? {}), renderer: "singleband", palette: event.target.value })} className="mt-1 block w-full rounded border border-neutral-700 bg-neutral-950 p-2 text-xs">
                {palettes.map((palette) => <option key={palette}>{palette}</option>)}
              </select>
            </label>
            <label className="text-[10px] text-neutral-400">Opacity · {Math.round(numberParam((params.style as Record<string, unknown> | undefined)?.opacity, 1) * 100)}%
              <input
                type="range" min="0" max="1" step="0.05"
                value={numberParam((params.style as Record<string, unknown> | undefined)?.opacity, 1)}
                onChange={(event) => setParam(index, "style", { ...((params.style as Record<string, unknown> | undefined) ?? {}), renderer: "singleband", opacity: Number(event.target.value) })}
                className="mt-2 block w-full"
              />
            </label>
          </div>
        )}
      </li>
    );
  }

  return (
    <div className="space-y-3 p-3">
      <Card>
        <div className="mb-2 flex items-center justify-between text-sm font-medium">
          <span>Saved skills</span><Badge>{skills.length}</Badge>
        </div>
        {skills.map((skill) => (
          <button key={skill.id} onClick={() => setId(skill.id)} className={`mb-1 flex w-full items-center gap-2 rounded p-2 text-left text-xs ${id === skill.id ? "bg-emerald-900/40" : "hover:bg-neutral-800"}`}>
            <span className="min-w-0 flex-1 truncate">{skill.name}</span><Badge>v{skill.version}</Badge>
          </button>
        ))}
        {active && (
          <>
            <p className="mt-2 text-xs text-neutral-400">{active.description}</p>
            <Button className="mt-2" disabled={busy || active.status !== "active"} onClick={() => void execute()}>{busy ? <Spinner /> : "Run skill"}</Button>
          </>
        )}
      </Card>

      <Card>
        <div className="mb-2 text-sm font-medium">Natural-language skill builder</div>
        <Input value={name} onChange={setName} placeholder="Optional name" />
        <textarea value={description} onChange={(event) => setDescription(event.target.value)} rows={4} className="mt-2 w-full rounded border border-neutral-700 bg-neutral-900 p-2 text-sm" placeholder="Describe the geospatial workflow…" />
        <Button className="mt-2" disabled={busy || !description.trim()} onClick={() => void generate()}>{busy ? <Spinner /> : "Generate draft"}</Button>
        {model && <p className="mt-1 text-[10px] text-neutral-500">Model: {model}</p>}
      </Card>

      {preview && (
        <Card>
          <div className="mb-2 flex items-center justify-between">
            <span className="text-sm font-medium">Visual workflow editor</span>
            <Badge>{preview.steps.length} / 10 steps</Badge>
          </div>
          <Input value={preview.name} onChange={(value) => updateDefinition((definition) => ({ ...definition, name: value }))} placeholder="Skill name" />
          <textarea value={preview.description} onChange={(event) => updateDefinition((definition) => ({ ...definition, description: event.target.value }))} rows={2} className="mt-2 w-full rounded border border-neutral-700 bg-neutral-900 p-2 text-xs" />
          <ol className="mt-3 space-y-2">{preview.steps.map(renderStep)}</ol>
          <div className="mt-3 flex items-center gap-2">
            <select value={newAction} onChange={(event) => setNewAction(event.target.value as SkillAction)} className="min-w-0 flex-1 rounded border border-neutral-700 bg-neutral-950 p-2 text-xs">
              {Object.entries(stepLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </select>
            <Button variant="ghost" disabled={preview.steps.length >= 10} onClick={addStep}>Add step</Button>
          </div>
          <details className="mt-3">
            <summary className="cursor-pointer text-xs text-neutral-400">Advanced definition editor (JSON)</summary>
            <textarea value={draft} onChange={(event) => { setDraft(event.target.value); setValidated(false); }} rows={12} spellCheck={false} className="mt-2 w-full rounded border border-neutral-700 bg-neutral-950 p-2 font-mono text-[11px]" />
          </details>
          <p className="mt-2 text-[10px] text-neutral-500">The server validates every layer/ROI reference and the declarative operation schema. No generated code is executed.</p>
          <div className="mt-3 flex flex-wrap justify-end gap-2">
            <Button variant="ghost" disabled={busy || !preview.steps.length} onClick={() => void validateDraft()}>{busy ? <Spinner /> : "Validate draft"}</Button>
            <Button disabled={busy || !validated || !preview.steps.length} onClick={() => void save()}>Approve and save version</Button>
          </div>
        </Card>
      )}

      <Card>
        <div className="mb-2 text-sm font-medium">Run history</div>
        {runs.map((run) => (
          <div key={run.id} className="mb-2 rounded border border-neutral-800 p-2 text-xs">
            <div className="flex justify-between"><span>{run.id.slice(0, 8)} · v{run.skill_version}</span><Badge tone={run.status === "succeeded" ? "ok" : run.status === "failed" ? "bad" : "info"}>{run.status}</Badge></div>
            {run.error_code && <p className="text-red-400">{run.error_code}</p>}
          </div>
        ))}
      </Card>
      {notice && <p role="status" className="text-xs text-emerald-300">{notice}</p>}
      {error && <p role="alert" className="text-xs text-red-400">{error}</p>}
    </div>
  );
}
