/** Typed gateway client — every request targets the gateway origin only. */

import { apiUrl, getSessionToken, setSessionToken } from "./runtime";

export class ApiError extends Error {
  code: string;
  status: number;

  constructor(code: string, message: string, status: number) {
    super(message);
    this.code = code;
    this.status = status;
  }
}

function token(): string | null {
  return getSessionToken();
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(init?.headers as Record<string, string> | undefined),
  };
  const bearer = token();
  if (bearer) headers["Authorization"] = `Bearer ${bearer}`;
  const response = await fetch(apiUrl(path), { ...init, headers });
  const text = await response.text();
  let body: unknown = null;
  try {
    body = text ? JSON.parse(text) : null;
  } catch {
    body = null;
  }
  if (!response.ok) {
    const envelope = (body as { error?: { code?: string; message?: string } })
      ?.error;
    throw new ApiError(
      envelope?.code ?? "http_error",
      envelope?.message ?? `HTTP ${response.status}`,
      response.status,
    );
  }
  return body as T;
}

export const api = {
  agentUiChatUrl: () => apiUrl("/api/v1/agent/ui-chat"),
  authHeaders: (): Record<string, string> => {
    const headers: Record<string, string> = {};
    const bearer = token();
    if (bearer) headers.Authorization = `Bearer ${bearer}`;
    return headers;
  },
  health: () => request<Health>("/api/health"),
  getWorkspace: () => request<{ configured: boolean }>("/api/v1/workspace"),
  createWorkspace: (path: string, overwrite_ok = false) =>
    request<{ configured: boolean }>("/api/v1/workspace", {
      method: "POST",
      body: JSON.stringify({ path, overwrite_ok }),
    }),
  getSettings: () =>
    request<{ settings: Settings }>("/api/v1/workspace/settings").then(
      (r) => r.settings,
    ),
  updateSettings: (patch: Partial<Settings> & { llm_api_key?: string }) =>
    request<{ settings: Settings }>("/api/v1/workspace/settings", {
      method: "PUT",
      body: JSON.stringify(patch),
    }).then((r) => r.settings),

  listRois: () =>
    request<{ rois: Roi[] }>("/api/v1/rois").then((r) => r.rois),
  createRoi: (name: string, geometry: GeoJSON.Geometry) =>
    request<Roi>("/api/v1/rois", {
      method: "POST",
      body: JSON.stringify({ name, geometry }),
    }),
  deleteRoi: (id: string) =>
    request<{ deleted: string }>(`/api/v1/rois/${id}`, { method: "DELETE" }),

  searchScenes: (roi_id: string, sensor: string, date_from: string, date_to: string) =>
    request<{ scenes: SceneInfo[] }>("/api/v1/data/search", {
      method: "POST",
      body: JSON.stringify({ roi_id, sensor, date_from, date_to }),
    }).then((r) => r.scenes),
  downloadScene: (
    roi_id: string,
    scene_id: string,
    sensor: string,
    date_from: string,
    date_to: string,
  ) =>
    request<{ job_id: string }>("/api/v1/data/download", {
      method: "POST",
      body: JSON.stringify({ roi_id, scene_id, sensor, date_from, date_to }),
    }),
  listScenes: (roi_id?: string) =>
    request<{ scenes: SceneRecord[] }>(
      `/api/v1/data/scenes${roi_id ? `?roi_id=${roi_id}` : ""}`,
    ).then((r) => r.scenes),
  sensors: () =>
    request<{ sensors: string[] }>("/api/v1/data/sensors").then(
      (r) => r.sensors,
    ),
  sceneTileUrl: (sceneRowId: string, bands = "red,green,blue") =>
    apiUrl(`/api/v1/data/tiles/${encodeURIComponent(sceneRowId)}/{z}/{x}/{y}.png?bands=${encodeURIComponent(bands)}`),
  basemapTileUrl: () => apiUrl("/api/v1/basemap/{z}/{x}/{y}.png"),

  ingest: (path: string) =>
    request<{ job_id: string }>("/api/v1/ingest", {
      method: "POST",
      body: JSON.stringify({ path }),
    }),
  listAssets: (include_deleted = false) =>
    request<{ assets: Asset[] }>(
      `/api/v1/assets?include_deleted=${include_deleted}`,
    ).then((r) => r.assets),
  deleteAsset: (id: string) =>
    request<{ deleted: string }>(`/api/v1/assets/${id}`, { method: "DELETE" }),
  search: (query: string, k = 8) =>
    request<{ hits: SearchHit[] }>("/api/v1/search", {
      method: "POST",
      body: JSON.stringify({ query, k }),
    }).then((r) => r.hits),
  ask: (question: string) =>
    request<AnswerReply>("/api/v1/ask", {
      method: "POST",
      body: JSON.stringify({ question }),
    }),

  getJob: (jobId: string) => request<Job>(`/api/v1/jobs/${jobId}`),
  listJobs: (limit=50) => request<{jobs:Job[]}>(`/api/v1/jobs?limit=${limit}`).then(r=>r.jobs),
  waitForJob: (jobId:string, onUpdate?:(job:Job)=>void) => waitForJob(jobId,onUpdate),
  cancelAgentRun: (runId: string) => request<{run_id:string;status:string;error_code:string|null}>(`/api/v1/agent/runs/${encodeURIComponent(runId)}/cancel`,{method:"POST"}),
  listAgentRuns: (limit=50) => request<{runs:AgentRun[]}>(`/api/v1/agent/runs?limit=${limit}`),
  listRunApprovals: (runId:string) => request<{approvals:AgentApproval[]}>(`/api/v1/agent/runs/${encodeURIComponent(runId)}/approvals`).then(r=>r.approvals),
  resolveApproval: (id:string, decision:"approve"|"reject") => request<AgentApproval>(`/api/v1/agent/approvals/${encodeURIComponent(id)}/${decision}`,{method:"POST"}),
  listMemories: (includeDisabled=true) => request<{memories:MemoryItem[]}>(`/api/v1/agent/memories?include_disabled=${includeDisabled}`).then(r=>r.memories),
  updateMemory: (id:string, patch:Partial<Pick<MemoryItem,"content"|"category"|"status">>) => request<MemoryItem>(`/api/v1/agent/memories/${encodeURIComponent(id)}`,{method:"PATCH",body:JSON.stringify(patch)}),
  deleteMemory: (id:string) => request<{deleted:string}>(`/api/v1/agent/memories/${encodeURIComponent(id)}`,{method:"DELETE"}),
  listMemoryProposals: (status?:MemoryProposal["status"]) => request<{proposals:MemoryProposal[]}>(`/api/v1/agent/memory-proposals${status ? `?status=${status}` : ""}`).then(r=>r.proposals),
  createMemoryProposal: (input:{content:string;category:string;rationale?:string}) => request<MemoryProposal>("/api/v1/agent/memory-proposals",{method:"POST",body:JSON.stringify(input)}),
  approveMemoryProposal: (id:string) => request<MemoryItem>(`/api/v1/agent/memory-proposals/${encodeURIComponent(id)}/approve`,{method:"POST"}),
  rejectMemoryProposal: (id:string) => request<{proposal_id:string;status:string}>(`/api/v1/agent/memory-proposals/${encodeURIComponent(id)}/reject`,{method:"POST"}),
  listLayers: () => request<{ layers: Layer[] }>("/api/v1/layers").then(r => r.layers),
  layerTileUrl: (layerId: string) => apiUrl(`/api/v1/data/layers/${encodeURIComponent(layerId)}/tiles/{z}/{x}/{y}.png`),
  layerBounds: (layerId: string) => request<{layer_id:string;bounds:[number,number,number,number]}>(`/api/v1/layers/${encodeURIComponent(layerId)}/bounds`),
  renameLayer: (layerId: string, name: string) => request<{id:string;name:string}>(`/api/v1/layers/${encodeURIComponent(layerId)}`,{method:"PATCH",body:JSON.stringify({name})}),
  deleteLayer: (layerId: string) => request<{deleted:string}>(`/api/v1/layers/${encodeURIComponent(layerId)}`,{method:"DELETE"}),
  updateLayerStyle: (layerId: string, style: Record<string,unknown>) => request<{layer_id:string;style:Record<string,unknown>}>(`/api/v1/layers/${encodeURIComponent(layerId)}/style`,{method:"PATCH",body:JSON.stringify({style})}),
  layerStatistics: (layer_ids: string[], roi_id?: string) => request<{job_id:string}>("/api/v1/analysis/statistics",{method:"POST",body:JSON.stringify({layer_ids,roi_id:roi_id||null})}),
  layerTimeSeries: (layer_ids: string[], target: {point?:[number,number];roi_id?:string}) => request<{job_id:string}>("/api/v1/analysis/time-series",{method:"POST",body:JSON.stringify({layer_ids,...target})}),
  calculateIndex: (input:{index:"ndvi"|"savi"|"evi";red_layer_id:string;nir_layer_id:string;blue_layer_id?:string;soil_factor?:number}) => request<{job_id:string}>("/api/v1/analysis/index",{method:"POST",body:JSON.stringify(input)}),
  listSkills: () => request<{skills:UserSkill[]}>("/api/v1/skills").then(r=>r.skills),
  draftSkill: (description:string,name?:string) => request<{definition:SkillDefinition;model:string}>("/api/v1/skills/draft",{method:"POST",body:JSON.stringify({description,name:name||null})}),
  validateSkill: (definition:SkillDefinition) => request<{valid:boolean;definition:SkillDefinition}>("/api/v1/skills/validate",{method:"POST",body:JSON.stringify({definition})}),
  saveSkill: (definition:SkillDefinition) => request<UserSkill>("/api/v1/skills",{method:"POST",body:JSON.stringify({definition})}),
  runSkill: (id:string) => request<{job_id:string;run_id:string}>("/api/v1/skills/"+id+"/run",{method:"POST"}),
  skillRuns: (id:string) => request<{runs:SkillRun[]}>("/api/v1/skills/"+id+"/runs").then(r=>r.runs),

  conversations: () =>
    request<{ conversations: Conversation[] }>("/api/v1/agent/conversations").then(
      (r) => r.conversations,
    ),
  conversation: (id: string) =>
    request<ConversationDetail>(`/api/v1/agent/conversations/${id}`),
  tools: () =>
    request<{ tools: { name: string; kind: string; description: string }[] }>(
      "/api/v1/agent/tools",
    ).then((r) => r.tools),
  reloadTools: () =>
    request<{ tools: { name: string; kind: string }[] }>(
      "/api/v1/agent/tools/reload",
      { method: "POST" },
    ),
};

/** POST /agent/chat and read its SSE stream, invoking `onEvent` per frame. */
export async function streamChat(
  message: string,
  conversationId: string | null,
  onEvent: (event: unknown) => void,
): Promise<string | null> {
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  const bearer = token();
  if (bearer) headers["Authorization"] = `Bearer ${bearer}`;
  const response = await fetch(apiUrl("/api/v1/agent/chat"), {
    method: "POST",
    headers,
    body: JSON.stringify({
      message,
      conversation_id: conversationId ?? undefined,
    }),
  });
  if (!response.ok || !response.body) {
    let code = "http_error";
    try {
      const body = await response.json();
      code = body?.error?.code ?? code;
    } catch {
      /* keep default */
    }
    throw new ApiError(code, `Chat failed (HTTP ${response.status})`, response.status);
  }
  return await readSseStream(response.body, (payload) => {
    try { onEvent(JSON.parse(payload)); } catch { /* ignore malformed event frames */ }
  });
}

/** Subscribe to live gateway events (jobs and Agent runs). */
export async function streamEvents(
  onEvent: (event: unknown) => void,
  signal?: AbortSignal,
  onConnected?: () => void,
): Promise<void> {
  const headers: Record<string, string> = {};
  const bearer = token();
  if (bearer) headers.Authorization = `Bearer ${bearer}`;
  const response = await fetch(apiUrl("/api/v1/events"), { headers, signal });
  if (!response.ok || !response.body) {
    throw new ApiError("events_unavailable", `Event stream failed (HTTP ${response.status})`, response.status);
  }
  onConnected?.();
  await readSseStream(response.body, (payload) => {
    try { onEvent(JSON.parse(payload)); } catch { /* ignore malformed event frames */ }
  });
}

/** Wait for a job using persisted gateway events, reconnecting if the event stream drops. */
export async function waitForJob(
  jobId: string,
  onUpdate?: (job: Job) => void,
): Promise<Job> {
  let current = await api.getJob(jobId);
  onUpdate?.(current);
  if (["succeeded", "failed", "cancelled"].includes(current.status)) return current;

  const controller = new AbortController();
  let settled = false;
  let resolveResult!: (job: Job) => void;
  let rejectResult!: (error: Error) => void;
  const result = new Promise<Job>((resolve, reject) => {
    resolveResult = resolve;
    rejectResult = reject;
  });
  const timeout = window.setTimeout(() => {
    if (settled) return;
    settled = true;
    controller.abort();
    rejectResult(new Error("Job wait timed out."));
  }, 10 * 60 * 1000);

  const finishIfTerminal = async () => {
    if (settled) return;
    try {
      const latest = await api.getJob(jobId);
      if (!["succeeded", "failed", "cancelled"].includes(latest.status)) return;
      settled = true;
      onUpdate?.(latest);
      resolveResult(latest);
      controller.abort();
    } catch (error) {
      if (!settled) {
        settled = true;
        rejectResult(error instanceof Error ? error : new Error(String(error)));
        controller.abort();
      }
    }
  };

  const connect = async () => {
    while (!settled) {
      try {
        await streamEvents((raw) => {
          const event = raw as {
            type?: string;
            job_id?: string;
            status?: Job["status"];
            progress?: number;
            stage?: string | null;
            error_code?: string | null;
          };
          if (event.type !== "job" || event.job_id !== jobId) return;
          current = {
            ...current,
            status: event.status ?? current.status,
            progress: event.progress ?? current.progress,
            stage: event.stage ?? current.stage,
            error_code: event.error_code ?? current.error_code,
            updated_at: Date.now() / 1000,
          };
          onUpdate?.(current);
          if (["succeeded", "failed", "cancelled"].includes(current.status)) {
            void finishIfTerminal();
          }
        }, controller.signal, () => { void finishIfTerminal(); });
      } catch (error) {
        if (settled || controller.signal.aborted) break;
      }
      if (!settled) {
        await new Promise((resolve) => window.setTimeout(resolve, 1000));
      }
    }
  };

  void connect();
  try {
    return await result;
  } finally {
    window.clearTimeout(timeout);
    controller.abort();
  }
}

/** Reconnect to a durable Agent run and replay events after the supplied sequence. */
export async function streamAgentRunEvents(
  runId: string,
  after: number,
  onEvent: (event: unknown) => void,
): Promise<string | null> {
  const headers: Record<string, string> = {};
  const bearer = token();
  if (bearer) headers.Authorization = `Bearer ${bearer}`;
  const response = await fetch(
    apiUrl(`/api/v1/agent/runs/${encodeURIComponent(runId)}/events?after=${after}`),
    { headers },
  );
  if (!response.ok || !response.body) {
    throw new ApiError("run_replay_failed", `Run replay failed (HTTP ${response.status})`, response.status);
  }
  return readSseStream(response.body, (payload) => {
    try { onEvent(JSON.parse(payload)); } catch { /* ignore malformed event frames */ }
  });
}

/** Parse an SSE byte stream into `data:` frames. Exported for tests. */
export async function readSseStream(
  stream: ReadableStream<Uint8Array>,
  onFrame: (data: string) => void,
): Promise<string | null> {
  const reader = stream.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let lastConversationId: string | null = null;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let newline = buffer.indexOf("\n");
    while (newline !== -1) {
      const line = buffer.slice(0, newline).trim();
      buffer = buffer.slice(newline + 1);
      if (line.startsWith("data: ")) {
        const payload = line.slice(6);
        onFrame(payload);
        try {
          const parsed = JSON.parse(payload) as { conversation_id?: string };
          if (parsed.conversation_id) lastConversationId = parsed.conversation_id;
        } catch {
          /* ignore malformed */
        }
      }
      newline = buffer.indexOf("\n");
    }
  }
  return lastConversationId;
}

export function setToken(value: string | null) {
  setSessionToken(value);
}

// --- type imports are type-only to keep the client tree-shakeable ---
import type {
  AnswerReply,
  AgentRun,
  AgentApproval,
  MemoryItem,
  MemoryProposal,
  Layer,
  SkillDefinition,
  SkillRun,
  UserSkill,
  Asset,
  Conversation,
  ConversationDetail,
  Health,
  Job,
  Roi,
  SceneInfo,
  SceneRecord,
  SearchHit,
  Settings,
} from "./types";
