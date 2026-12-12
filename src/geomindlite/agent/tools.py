"""Built-in agent tools (agent-chat spec).

Each tool is a plain async function over an AgentContext (workspace + SSE
emitter). Path-taking tools are sandboxed to the workspace root.
"""

from __future__ import annotations

import json
import logging
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from anyio import to_thread

from geomindlite.errors import GeoLiteError

log = logging.getLogger("geomindlite.agent.tools")

EmitFn = Callable[[dict], Awaitable[None]]


@dataclass
class AgentContext:
    """Per-turn context handed to tool functions."""

    workspace: Any  # Workspace
    state: Any  # AppState (jobs, embedder cache)
    emit: EmitFn  # SSE event emitter
    run_id: str | None = None
    conversation_id: str | None = None
    citation_keys: dict[str, Any] = field(default_factory=dict)  # [S#] → hit
    _key_counter: int = 0

    def next_citation_key(self, hit_provenance: dict) -> str:
        self._key_counter += 1
        key = f"S{self._key_counter}"
        self.citation_keys[key] = hit_provenance
        return key


@dataclass
class ToolSpec:
    name: str
    description: str
    parameters: dict  # JSON schema
    fn: Callable[[AgentContext, dict], Awaitable[Any]]
    kind: str = "builtin"
    requires_approval: bool = False


def _resolve_sandboxed(workspace: Any, raw_path: str) -> Path:
    root = workspace.root.resolve()
    candidate = (root / raw_path).resolve()
    if not (candidate == root or root in candidate.parents):
        raise GeoLiteError(
            "path_outside_workspace",
            "Path escapes the workspace sandbox.",
            http_status=400,
        )
    return candidate


async def tool_memory_search(ctx: AgentContext, args: dict) -> Any:
    query = str(args.get("query", "")).strip()
    k = min(int(args.get("k", 6)), 20)
    if not query:
        raise GeoLiteError("invalid_arguments", "query is required")
    from geomindlite.embeddings.factory import build_embedder
    from geomindlite.retrieval.search import hybrid_search

    embedder = build_embedder(ctx.workspace.settings)
    hits = await to_thread.run_sync(
        lambda: hybrid_search(ctx.workspace, query, k=k, embedder=embedder)
    )
    out = []
    for hit in hits:
        key = ctx.next_citation_key(hit.provenance())
        out.append(
            {
                "key": f"[{key}]",
                "title": hit.asset_title,
                "locator": hit.locator,
                "text": hit.text[:800],
            }
        )
    return {"results": out, "count": len(out)}


async def tool_memory_propose(ctx: AgentContext, args: dict) -> Any:
    content = args.get("content")
    category = args.get("category", "general")
    rationale = args.get("rationale", "")
    if not isinstance(content, str) or not content.strip() or len(content.strip()) > 2000:
        raise GeoLiteError("invalid_arguments", "content must contain 1–2000 characters")
    if not isinstance(category, str) or not category.strip() or len(category.strip()) > 50:
        raise GeoLiteError("invalid_arguments", "category must contain 1–50 characters")
    if not isinstance(rationale, str) or len(rationale) > 500:
        raise GeoLiteError("invalid_arguments", "rationale must be at most 500 characters")
    proposal_id = uuid.uuid4().hex[:16]
    created_at = time.time()

    def persist(conn) -> None:
        conn.execute(
            "INSERT INTO memory_proposal "
            "(id,category,content,rationale,status,source_run_id,"
            "source_conversation_id,created_at) "
            "VALUES (?,?,?,?,'pending',?,?,?)",
            (proposal_id, category.strip(), content.strip(), rationale.strip(),
             ctx.run_id, ctx.conversation_id, created_at),
        )

    await to_thread.run_sync(lambda: ctx.workspace.db.write(persist))
    await ctx.emit({
        "type": "memory_proposal", "proposal_id": proposal_id,
        "category": category.strip(),
    })
    return {"proposal_id": proposal_id, "status": "pending", "requires_user_approval": True}


async def tool_memory_ingest(ctx: AgentContext, args: dict) -> Any:
    raw = str(args.get("path", ""))
    path = _resolve_sandboxed(ctx.workspace, raw)
    from geomindlite.embeddings.factory import build_embedder
    from geomindlite.ingest.pipeline import ingest_file

    embedder = build_embedder(ctx.workspace.settings)
    result = await to_thread.run_sync(
        lambda: ingest_file(ctx.workspace, path, embedder)
    )
    return {
        "asset_id": result.asset_id,
        "revision_id": result.revision_id,
        "digest": result.digest,
        "segments": result.segments,
        "reused": result.reused,
    }


async def tool_answer(ctx: AgentContext, args: dict) -> Any:
    from geomindlite.embeddings.factory import build_embedder
    from geomindlite.qa.service import ask as ask_service

    question = str(args.get("question", "")).strip()
    if not question:
        raise GeoLiteError("invalid_arguments", "question is required")
    embedder = build_embedder(ctx.workspace.settings)
    result = await ask_service(
        ctx.workspace,
        ctx.workspace.settings,
        question,
        embedder=embedder,
    )
    return {
        "answer_id": result.answer_id,
        "text": result.text,
        "abstained": result.abstained,
        "abstention_reason": result.abstention_reason,
        "citations": result.citations,
    }


async def tool_roi_create(ctx: AgentContext, args: dict) -> Any:
    import uuid

    from shapely.geometry import shape

    name = str(args.get("name", "ROI")).strip() or "ROI"
    geometry = args.get("geometry")
    if not isinstance(geometry, dict):
        raise GeoLiteError("invalid_arguments", "geometry must be GeoJSON")
    geom = shape(geometry)
    if geom.geom_type not in ("Polygon", "MultiPolygon") or geom.is_empty:
        raise GeoLiteError("invalid_geometry", "ROI must be a non-empty polygon")

    roi_id = uuid.uuid4().hex[:16]

    def persist(conn) -> None:
        conn.execute(
            "INSERT INTO roi (id, name, geometry) VALUES (?, ?, ?)",
            (roi_id, name, json.dumps(geometry)),
        )

    await to_thread.run_sync(lambda: ctx.workspace.db.write(persist))
    await ctx.emit(
        {
            "type": "map_action",
            "action": "add_roi",
            "roi_id": roi_id,
            "name": name,
            "geometry": geometry,
        }
    )
    bounds = [round(v, 5) for v in geom.bounds]
    await ctx.emit(
        {"type": "map_action", "action": "focus", "bounds": bounds}
    )
    return {"roi_id": roi_id, "name": name, "bounds": bounds}


async def tool_scene_search(ctx: AgentContext, args: dict) -> Any:
    from geomindlite.scenes.adapter import build_adapter

    sensor = str(args.get("sensor", "landsat"))
    roi_id = str(args.get("roi_id", ""))
    date_from = str(args.get("date_from", ""))
    date_to = str(args.get("date_to", ""))
    if not roi_id or not date_from or not date_to:
        raise GeoLiteError(
            "invalid_arguments", "roi_id, date_from, date_to are required"
        )

    def get_roi(conn):
        row = conn.execute(
            "SELECT geometry FROM roi WHERE id = ?", (roi_id,)
        ).fetchone()
        return json.loads(row["geometry"]) if row else None

    geometry = await to_thread.run_sync(
        lambda: ctx.workspace.db.read(get_roi)
    )
    if geometry is None:
        raise GeoLiteError("roi_not_found", f"No ROI {roi_id}", http_status=404)
    adapter = build_adapter(sensor, ctx.workspace.root / "cache" / "stac")
    scenes = await to_thread.run_sync(
        lambda: adapter.search(geometry, (date_from, date_to))
    )
    return {
        "scenes": [
            {
                "scene_id": s.scene_id,
                "date": s.date,
                "cloud_cover": s.cloud_cover,
                "sensor": s.sensor or sensor,
            }
            for s in scenes
        ]
    }


async def tool_scene_download(ctx: AgentContext, args: dict) -> Any:
    from geomindlite.scenes.adapter import build_adapter
    from geomindlite.scenes.service import run_download

    sensor = str(args.get("sensor", "landsat"))
    roi_id = str(args.get("roi_id", ""))
    scene_id = str(args.get("scene_id", ""))
    date_from = str(args.get("date_from", ""))
    date_to = str(args.get("date_to", ""))
    if not (roi_id and scene_id and date_from and date_to):
        raise GeoLiteError(
            "invalid_arguments",
            "roi_id, scene_id, date_from, date_to are required",
        )

    def get_roi(conn):
        row = conn.execute(
            "SELECT geometry FROM roi WHERE id = ?", (roi_id,)
        ).fetchone()
        return json.loads(row["geometry"]) if row else None

    geometry = await to_thread.run_sync(
        lambda: ctx.workspace.db.read(get_roi)
    )
    if geometry is None:
        raise GeoLiteError("roi_not_found", f"No ROI {roi_id}", http_status=404)
    adapter = build_adapter(sensor, ctx.workspace.root / "cache" / "stac")

    async def run(handle) -> dict:
        registration = await run_download(
            ctx.workspace,
            adapter,
            sensor,
            roi_id,
            geometry,
            (date_from, date_to),
            scene_id,
            on_progress=handle.set_progress,
        )
        return {
            "scene_id": registration.scene_id,
            "digest": registration.digest,
            "asset_id": registration.asset_id,
            "reused": registration.reused,
        }

    job_id = await ctx.state.jobs.submit("scene-download", run, parent_run_id=ctx.run_id)
    await ctx.emit(
        {
            "type": "map_action",
            "action": "job_started",
            "job_id": job_id,
            "scene_id": scene_id,
        }
    )
    return {"job_id": job_id, "note": "download running as background job"}


async def tool_map_focus(ctx: AgentContext, args: dict) -> Any:
    bounds = args.get("bounds")
    if (
        not isinstance(bounds, list)
        or len(bounds) != 4
        or not all(isinstance(v, (int, float)) for v in bounds)
    ):
        raise GeoLiteError(
            "invalid_arguments", "bounds must be [west, south, east, north]"
        )
    await ctx.emit(
        {"type": "map_action", "action": "focus", "bounds": bounds}
    )
    return {"focused": bounds}


async def tool_file_read(ctx: AgentContext, args: dict) -> Any:
    raw = str(args.get("path", ""))
    path = _resolve_sandboxed(ctx.workspace, raw)
    if not path.is_file():
        raise GeoLiteError("file_not_found", f"No file {raw}", http_status=404)
    if path.stat().st_size > 100_000:
        raise GeoLiteError(
            "file_too_large", "Files above 100KB are not read by tools."
        )
    text = path.read_text(encoding="utf-8", errors="replace")
    return {"path": raw, "size": len(text), "text": text[:20_000]}



async def tool_layer_list(ctx: AgentContext, args: dict) -> Any:
    from geomindlite.analysis import list_layers

    return {"layers": await to_thread.run_sync(
        lambda: ctx.workspace.db.read(list_layers)
    )}


async def tool_layer_statistics(ctx: AgentContext, args: dict) -> Any:
    from geomindlite.analysis import multi_layer_statistics

    layer_ids = args.get("layer_ids")
    if not isinstance(layer_ids, list) or not layer_ids:
        raise GeoLiteError("invalid_arguments", "layer_ids must be a non-empty array")

    async def run(handle):
        handle.set_progress(0.1, "statistics")
        result = await to_thread.run_sync(
            lambda: multi_layer_statistics(
                ctx.workspace, layer_ids, args.get("roi_id"),
                cancel_check=handle.raise_if_cancelled,
            )
        )
        handle.set_progress(1.0, "complete")
        return result

    job_id = await ctx.state.jobs.submit("agent-layer-statistics", run, parent_run_id=ctx.run_id)
    return {"job_id": job_id, "status": "running"}


async def tool_time_series(ctx: AgentContext, args: dict) -> Any:
    from geomindlite.analysis import extract_time_series

    layer_ids = args.get("layer_ids")
    if not isinstance(layer_ids, list) or not layer_ids:
        raise GeoLiteError("invalid_arguments", "layer_ids must be a non-empty array")

    async def run(handle):
        handle.set_progress(0.1, "sampling")
        result = await to_thread.run_sync(
            lambda: extract_time_series(
                ctx.workspace, layer_ids, point=args.get("point"), roi_id=args.get("roi_id"),
                cancel_check=handle.raise_if_cancelled,
            )
        )
        handle.set_progress(1.0, "complete")
        return result

    job_id = await ctx.state.jobs.submit("agent-layer-time-series", run, parent_run_id=ctx.run_id)
    return {"job_id": job_id, "status": "running"}


async def tool_calculate_index(ctx: AgentContext, args: dict) -> Any:
    from geomindlite.analysis import calculate_index

    async def run(handle):
        handle.set_progress(0.05, "validating-input-grids")
        result = await to_thread.run_sync(
            lambda: calculate_index(
                ctx.workspace, str(args.get("index", "")),
                str(args.get("red_layer_id", "")), str(args.get("nir_layer_id", "")),
                args.get("blue_layer_id"), args.get("soil_factor", 0.5),
                cancel_check=handle.raise_if_cancelled,
            )
        )
        handle.set_progress(1.0, "complete")
        return result

    job_id = await ctx.state.jobs.submit("agent-raster-index", run, parent_run_id=ctx.run_id)
    return {"job_id": job_id, "status": "running"}


async def tool_layer_style(ctx: AgentContext, args: dict) -> Any:
    from geomindlite.analysis import update_layer_style

    layer_id = args.get("layer_id")
    style = args.get("style")
    if not isinstance(layer_id, str) or not isinstance(style, dict):
        raise GeoLiteError("invalid_arguments", "layer_id and style are required")
    result = await to_thread.run_sync(
        lambda: update_layer_style(ctx.workspace, layer_id, style)
    )
    await ctx.emit({"type": "map_action", "action": "layer_refresh", "layer_id": layer_id})
    return result


async def tool_analysis_job_get(ctx: AgentContext, args: dict) -> Any:
    job_id = str(args.get("job_id", "")).strip()
    if not job_id:
        raise GeoLiteError("invalid_arguments", "job_id is required")
    job = ctx.state.jobs.get(job_id, include_result=True)
    if job is None:
        raise GeoLiteError("job_not_found", "Analysis job was not found.", http_status=404)
    result = job.get("result")
    if job.get("status") == "succeeded" and isinstance(result, dict) and result.get("id"):
        await ctx.emit({
            "type": "map_action", "action": "layer_add",
            "layer_id": result["id"], "name": result.get("name", result["id"]),
        })
    return job


async def tool_skill_draft(ctx: AgentContext, args: dict) -> Any:
    from geomindlite.skills import draft_skill

    description = args.get("description")
    if not isinstance(description, str) or not description.strip():
        raise GeoLiteError("invalid_arguments", "description is required")
    return await draft_skill(ctx.workspace, description, args.get("name"))


def builtin_tools() -> list[ToolSpec]:
    return [
        ToolSpec(
            "layer_list",
            "List available raster layers and their metadata in the current workspace.",
            {"type": "object", "properties": {}},
            tool_layer_list,
        ),
        ToolSpec(
            "layer_statistics",
            "Calculate deterministic global or ROI statistics for multiple raster layers. "
            "Returns a job ID; poll analysis_job_get.",
            {"type": "object", "properties": {
                "layer_ids": {
                    "type": "array", "items": {"type": "string"},
                    "minItems": 1, "maxItems": 50,
                },
                "roi_id": {"type": "string"}
            }, "required": ["layer_ids"]},
            tool_layer_statistics,
        ),
        ToolSpec(
            "layer_time_series",
            "Extract point samples or ROI means. Provide exactly one target: "
            "point [lon,lat] or roi_id. Returns a background job ID.",
            {"type": "object", "properties": {
                "layer_ids": {
                    "type": "array", "items": {"type": "string"},
                    "minItems": 1, "maxItems": 500,
                },
                "point": {
                    "type": "array", "items": {"type": "number"},
                    "minItems": 2, "maxItems": 2,
                },
                "roi_id": {"type": "string"}
            }, "required": ["layer_ids"]},
            tool_time_series,
        ),
        ToolSpec(
            "raster_calculate_index",
            "Create an NDVI, SAVI or EVI derived raster. Inputs must share the exact same grid. "
            "Returns a background job ID.",
            {"type": "object", "properties": {
                "index": {"type": "string", "enum": ["ndvi", "savi", "evi"]},
                "red_layer_id": {"type": "string"}, "nir_layer_id": {"type": "string"},
                "blue_layer_id": {"type": "string"},
                "soil_factor": {"type": "number", "minimum": 0, "maximum": 1},
            }, "required": ["index", "red_layer_id", "nir_layer_id"]},
            tool_calculate_index,
            requires_approval=True,
        ),
        ToolSpec(
            "layer_set_style",
            "Change a layer's single-band palette/stretch/opacity or its same-scene RGB bands.",
            {"type": "object", "properties": {
                "layer_id": {"type": "string"}, "style": {"type": "object"}
            }, "required": ["layer_id", "style"]},
            tool_layer_style,
            requires_approval=True,
        ),
        ToolSpec(
            "analysis_job_get",
            "Check an analysis job and retrieve its result when complete. "
            "Poll using the returned job_id.",
            {
                "type": "object", "properties": {"job_id": {"type": "string"}},
                "required": ["job_id"],
            },
            tool_analysis_job_get,
        ),
        ToolSpec(
            "skill_draft",
            "Draft a safe, natural-language geospatial skill. This only creates a preview; "
            "it never saves or executes the skill.",
            {"type": "object", "properties": {
                "description": {"type": "string", "minLength": 1, "maxLength": 4000},
                "name": {"type": "string", "maxLength": 80}
            }, "required": ["description"]},
            tool_skill_draft,
        ),

        ToolSpec(
            name="memory_propose",
            description="Only when the user explicitly asks to remember or save a preference, "
            "create a pending Memory proposal. It is never approved or saved automatically.",
            parameters={
                "type": "object",
                "properties": {
                    "content": {"type": "string", "minLength": 1, "maxLength": 2000},
                    "category": {"type": "string", "minLength": 1, "maxLength": 50},
                    "rationale": {"type": "string", "maxLength": 500},
                },
                "required": ["content", "category"],
            },
            fn=tool_memory_propose,
        ),
        ToolSpec(
            name="memory_search",
            description="Search ingested documents and data notes. Results "
            "carry citation keys [S#] you must use when citing them.",
            parameters={
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "k": {"type": "integer", "minimum": 1, "maximum": 20},
                },
                "required": ["query"],
            },
            fn=tool_memory_search,
        ),
        ToolSpec(
            name="memory_ingest",
            description="Ingest a file from the workspace into memory "
            "(markdown, text, code, PDF, GeoJSON, Shapefile, GeoTIFF).",
            parameters={
                "type": "object",
                "properties": {"path": {"type": "string"}},
                "required": ["path"],
            },
            fn=tool_memory_ingest,
            requires_approval=True,
        ),
        ToolSpec(
            name="answer",
            description="Run the full cited QA flow for a question over "
            "memory. Returns a cited answer or an explicit abstention.",
            parameters={
                "type": "object",
                "properties": {"question": {"type": "string"}},
                "required": ["question"],
            },
            fn=tool_answer,
        ),
        ToolSpec(
            name="roi_create",
            description="Create a named ROI polygon (GeoJSON lon/lat). "
            "Adds it to the map and focuses it.",
            parameters={
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "geometry": {"type": "object"},
                },
                "required": ["name", "geometry"],
            },
            fn=tool_roi_create,
            requires_approval=True,
        ),
        ToolSpec(
            "scene_search",
            "Search satellite scenes (landsat, sentinel-2, sentinel-1, "
            "sentinel-1-rtc, hls-l30, hls-s30) over an ROI and date range.",
            {
                "type": "object",
                "properties": {
                    "roi_id": {"type": "string"},
                    "sensor": {"type": "string"},
                    "date_from": {"type": "string", "description": "YYYY-MM-DD"},
                    "date_to": {"type": "string", "description": "YYYY-MM-DD"},
                },
                "required": ["roi_id", "sensor", "date_from", "date_to"],
            },
            tool_scene_search,
        ),
        ToolSpec(
            "scene_download",
            "Download a specific scene for an ROI as a background job.",
            {
                "type": "object",
                "properties": {
                    "roi_id": {"type": "string"},
                    "scene_id": {"type": "string"},
                    "sensor": {"type": "string"},
                    "date_from": {"type": "string"},
                    "date_to": {"type": "string"},
                },
                "required": ["roi_id", "scene_id", "sensor", "date_from", "date_to"],
            },
            tool_scene_download,
            requires_approval=True,
        ),
        ToolSpec(
            "map_focus",
            "Move the user's map viewport to bounds [west, south, east, north].",
            {
                "type": "object",
                "properties": {
                    "bounds": {
                        "type": "array",
                        "items": {"type": "number"},
                        "minItems": 4,
                        "maxItems": 4,
                    }
                },
                "required": ["bounds"],
            },
            tool_map_focus,
        ),
        ToolSpec(
            "file_read",
            "Read a text file inside the workspace sandbox.",
            {
                "type": "object",
                "properties": {"path": {"type": "string"}},
                "required": ["path"],
            },
            tool_file_read,
        ),
    ]
