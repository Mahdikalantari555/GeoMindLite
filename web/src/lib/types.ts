export interface Health {
  ok: boolean;
  version: string;
  workspace: {
    configured: boolean;
    path?: string;
    schema_version?: number;
    fts_ready?: boolean;
    vector_ready?: boolean;
  };
  search_readiness: "full" | "degraded" | "unavailable";
}

export interface Settings {
  llm_provider: string;
  llm_model_id: string;
  llm_api_base_url: string;
  llm_api_key_env: string;
  embedding_provider: string;
  embedding_model: string;
  offline: boolean;
}

export interface Roi {
  id: string;
  name: string;
  geometry: GeoJSON.Geometry;
  created_at: string;
}

export interface SceneInfo {
  scene_id: string;
  date: string | null;
  cloud_cover: number | null;
  sensor: string;
}

export interface SceneRecord {
  id: string;
  roi_id: string | null;
  sensor: string;
  scene_id: string;
  date: string | null;
  cloud_cover: number | null;
  directory: string;
  digest: string;
  asset_id: string | null;
  revision_id: string | null;
  created_at: string;
}

export interface Job {
  job_id: string;
  kind: string;
  status: "pending" | "running" | "succeeded" | "failed" | "cancelled";
  progress: number;
  stage: string | null;
  error_code: string | null;
  result?: Record<string, unknown>;
}

export interface Asset {
  id: string;
  kind: string;
  title: string | null;
  source_path: string | null;
  deleted: boolean;
  created_at: string;
  revision_id: string | null;
  digest: string | null;
  segments: number | null;
}

export interface SearchHit {
  segment_id: string;
  text: string;
  relevance: number;
  rank: number;
  title: string | null;
  source_path: string | null;
  locator: Record<string, unknown>;
}

export interface AnswerReply {
  answer_id: string;
  question: string;
  text: string;
  abstained: boolean;
  abstention_reason: string | null;
  citations: { segment_id: string; locator: Record<string, unknown> }[];
  evidence: { segment_id: string; title: string | null }[];
}

export type AgentEvent =
  | { type: "status"; stage: string }
  | { type: "tool_call"; name: string; arguments: Record<string, unknown> }
  | { type: "tool_result"; name: string; result: string }
  | { type: "message"; text: string }
  | {
      type: "map_action";
      action: "focus" | "add_roi" | "job_started";
      bounds?: number[];
      roi_id?: string;
      name?: string;
      geometry?: GeoJSON.Geometry;
      job_id?: string;
      scene_id?: string;
    }
  | { type: "error"; code: string }
  | { type: "done"; conversation_id: string };

export interface Conversation {
  id: string;
  title: string | null;
  created_at: string;
}

export interface ConversationDetail extends Conversation {
  turns: { role: string; content: string; created_at: string }[];
}
