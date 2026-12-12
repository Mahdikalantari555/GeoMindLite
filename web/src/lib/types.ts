export interface Health {
  ok: boolean;
  version: string;
  project?: {
    configured: boolean;
    name?: string;
    is_default?: boolean;
    path?: string;
    schema_version?: number;
    fts_ready?: boolean;
    vector_ready?: boolean;
  };
  /** Legacy response alias retained while older clients migrate. */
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
  parent_run_id?: string | null;
  status: "pending" | "running" | "succeeded" | "failed" | "cancelled";
  progress: number;
  stage: string | null;
  error_code: string | null;
  correlation_id?: string;
  created_at?: number;
  updated_at?: number;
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
  | { type: "text_start"; id: string }
  | { type: "text_delta"; id: string; delta: string }
  | { type: "text_end"; id: string }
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
  | { type: "memory_proposal"; proposal_id: string; category: string }
  | { type: "approval_required"; approval_id: string; tool_name: string; summary: string }
  | { type: "approval_resolved"; approval_id: string; tool_name: string; status: "approved" | "rejected" | "expired" }
  | { type: "done"; conversation_id: string };

export interface MemoryItem {
  id: string;
  category: string;
  content: string;
  status: "active" | "disabled";
  source_run_id: string | null;
  source_conversation_id: string | null;
  created_at: number;
  updated_at: number;
}

export interface MemoryProposal {
  id: string;
  category: string;
  content: string;
  rationale: string;
  status: "pending" | "approved" | "rejected";
  source_run_id: string | null;
  source_conversation_id: string | null;
  memory_id: string | null;
  created_at: number;
  resolved_at: number | null;
}

export interface AgentApproval {
  id: string;
  run_id: string;
  tool_name: string;
  summary: string;
  status: "pending" | "approved" | "rejected" | "expired";
  created_at: number;
  resolved_at: number | null;
}

export interface AgentRun {
  run_id: string;
  conversation_id: string;
  status: "pending" | "running" | "completed" | "failed" | "cancelled" | "interrupted";
  error_code: string | null;
  last_sequence: number;
  created_at: number;
  updated_at: number;
}

export interface Conversation {
  id: string;
  title: string | null;
  created_at: string;
}

export interface ConversationDetail extends Conversation {
  turns: { role: string; content: string; created_at: string }[];
}

export interface Layer {id:string;name:string;kind:string;source_path:string;scene_row_id?:string|null;band:string;acquired_at:string|null;sensor:string|null;crs:string|null;width:number;height:number;dtype:string;nodata:number|null;metadata:Record<string,unknown>;style:Record<string,unknown>;}
export interface SkillDefinition {schema_version:1;name:string;description:string;steps:{action:"statistics"|"time_series"|"calculate_index"|"set_style";params:Record<string,unknown>}[];}
export interface UserSkill {id:string;name:string;description:string;version:number;status:string;created_at:string;updated_at:string;}
export interface SkillRun {id:string;skill_version:number;status:string;inputs:string;result:string;error_code:string|null;created_at:string;}
