"""Safe, versioned user-authored geospatial workflows."""

from __future__ import annotations

import json
import math
import uuid
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from geomindlite.analysis import (
    calculate_index,
    extract_time_series,
    multi_layer_statistics,
    update_layer_style,
)
from geomindlite.errors import GeoLiteError
from geomindlite.qa.llm import chat


class SkillStep(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["statistics", "time_series", "calculate_index", "set_style"]
    params: dict[str, Any]


class SkillDefinition(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal[1] = 1
    name: str = Field(min_length=1, max_length=80)
    description: str = Field(min_length=1, max_length=500)
    steps: list[SkillStep] = Field(min_length=1, max_length=10)


_ALLOWED_PARAMS = {
    "statistics": {"layer_ids", "roi_id"},
    "time_series": {"layer_ids", "point", "roi_id"},
    "calculate_index": {
        "index", "red_layer_id", "nir_layer_id", "blue_layer_id", "soil_factor",
    },
    "set_style": {"layer_id", "style"},
}


def validate_definition(raw: dict[str, Any], workspace: Any) -> SkillDefinition:
    try:
        definition = SkillDefinition.model_validate(raw)
    except ValidationError as exc:
        raise GeoLiteError(
            "invalid_skill", "Skill definition does not match schema_version 1.", http_status=422
        ) from exc

    available_layers = workspace.db.read(
        lambda conn: {row["id"] for row in conn.execute("SELECT id FROM layer").fetchall()}
    )
    available_rois = workspace.db.read(
        lambda conn: {row["id"] for row in conn.execute("SELECT id FROM roi").fetchall()}
    )

    for index, step in enumerate(definition.steps, start=1):
        params = step.params
        if set(params) - _ALLOWED_PARAMS[step.action]:
            raise GeoLiteError(
                "invalid_skill", f"Step {index} contains unsupported parameters.", http_status=422
            )

        if step.action in {"statistics", "time_series"}:
            layer_ids = params.get("layer_ids")
            maximum = 50 if step.action == "statistics" else 500
            if (
                not isinstance(layer_ids, list) or not 1 <= len(layer_ids) <= maximum
                or any(
                    not isinstance(item, str) or item not in available_layers
                    for item in layer_ids
                )
            ):
                raise GeoLiteError(
                    "invalid_skill",
                    f"Step {index} references missing layers or exceeds its layer limit.",
                    http_status=422,
                )
            roi_id = params.get("roi_id")
            if roi_id is not None and (not isinstance(roi_id, str) or roi_id not in available_rois):
                raise GeoLiteError(
                    "invalid_skill", f"Step {index} references an unknown ROI.", http_status=422
                )
            if step.action == "time_series":
                point = params.get("point")
                if (point is None) == (roi_id is None):
                    raise GeoLiteError(
                        "invalid_skill",
                        f"Step {index} must define exactly one point or ROI target.",
                        http_status=422,
                    )
                if point is not None and (
                    not isinstance(point, list) or len(point) != 2
                    or not all(
                        isinstance(value, (int, float)) and math.isfinite(value)
                        for value in point
                    )
                    or not -180 <= point[0] <= 180 or not -90 <= point[1] <= 90
                ):
                    raise GeoLiteError(
                        "invalid_skill", f"Step {index} has an invalid WGS84 point.",\n                        http_status=422
                    )

        elif step.action == "calculate_index":
            required = {"index", "red_layer_id", "nir_layer_id"}
            if not required.issubset(params):
                raise GeoLiteError(
                    "invalid_skill", f"Step {index} is missing index inputs.", http_status=422
                )
            if (
                not isinstance(params["index"], str)
                or params["index"] not in {"ndvi", "savi", "evi"}
            ):
                raise GeoLiteError(
                    "invalid_skill", f"Step {index} requests an unsupported index.", http_status=422
                )
            ids = [params["red_layer_id"], params["nir_layer_id"]]
            if params["index"] == "evi":
                if not params.get("blue_layer_id"):
                    raise GeoLiteError(
                        "invalid_skill", f"Step {index} requires a blue layer.", http_status=422
                    )
                ids.append(params["blue_layer_id"])
            if any(
                not isinstance(layer_id, str) or layer_id not in available_layers
                for layer_id in ids
            ):
                raise GeoLiteError(
                    "invalid_skill", f"Step {index} references an unknown band layer.",\n                    http_status=422
                )
            soil = params.get("soil_factor", 0.5)
            if not isinstance(soil, (int, float)) or not math.isfinite(soil) or not 0 <= soil <= 1:
                raise GeoLiteError(
                    "invalid_skill", f"Step {index} has an invalid soil factor.", http_status=422
                )

        elif step.action == "set_style":
            layer_id = params.get("layer_id")
            style = params.get("style")
            if (
                not isinstance(layer_id, str) or layer_id not in available_layers
                or not isinstance(style, dict)
            ):
                raise GeoLiteError(
                    "invalid_skill", f"Step {index} requires an existing layer and style.",\n                    http_status=422
                )
            if set(style) - {"renderer", "palette", "min", "max", "opacity", "rgb_bands"}:
                raise GeoLiteError(
                    "invalid_skill", f"Step {index} contains unsupported style properties.",\n                    http_status=422
                )
            renderer = style.get("renderer", "singleband")
            if not isinstance(renderer, str) or renderer not in {"singleband", "rgb"}:
                raise GeoLiteError(
                    "invalid_skill", f"Step {index} uses an unsupported renderer.", http_status=422
                )
            opacity = style.get("opacity", 1.0)
            if (
                not isinstance(opacity, (int, float))
                or not math.isfinite(opacity) or not 0 <= opacity <= 1
            ):
                raise GeoLiteError(
                    "invalid_skill", f"Step {index} has invalid opacity.", http_status=422
                )
            if renderer == "singleband":
                palette = style.get("palette", "grayscale")
                if (
                    not isinstance(palette, str)
                    or palette not in {"grayscale", "viridis", "rdylgn", "spectral", "magma"}
                ):
                    raise GeoLiteError(\n                        "invalid_skill", f"Step {index} uses an unsupported palette.",\n                        http_status=422,\n                    )
                if "min" in style or "max" in style:
                    low, high = style.get("min"), style.get("max")
                    if (
                        not isinstance(low, (int, float)) or not isinstance(high, (int, float))
                        or not math.isfinite(low) or not math.isfinite(high) or low >= high
                    ):
                        raise GeoLiteError(\n                            "invalid_skill", f"Step {index} has an invalid display range.",\n                            http_status=422,\n                        )
            else:
                bands = style.get("rgb_bands")
                if (
                    not isinstance(bands, list) or len(bands) != 3
                    or any(not isinstance(band, str) or not band for band in bands)
                    or len(set(bands)) != 3
                ):
                    raise GeoLiteError(\n                        "invalid_skill", f"Step {index} requires three distinct RGB bands.",\n                        http_status=422,\n                    )

    return definition


async def draft_skill(workspace: Any, description: str, name: str | None = None) -> dict[str, Any]:
    system = (
        "Convert the user's geospatial routine into a schema_version 1 GeoMindLite skill. "
        "Return JSON only with keys schema_version, name, description, steps. "
         "Allowed actions: statistics(layer_ids, roi_id?), time_series(layer_ids, exactly one of "
        "point or roi_id), "
        "calculate_index(index, red_layer_id, nir_layer_id, blue_layer_id?, soil_factor?), "
        "set_style(layer_id, style). Use only layer and ROI IDs supplied in the workspace context. "
        "Never invent IDs. Do not output code, shell commands, file paths or unsupported actions. "
        "If required inputs are absent, produce the smallest safe draft and describe "
        "the missing inputs."
    )
    layers = workspace.db.read(
        lambda conn: [dict(row) for row in conn.execute(
            "SELECT id,name,band,acquired_at,sensor FROM layer ORDER BY acquired_at DESC LIMIT 300"
        ).fetchall()]
    )
    rois = workspace.db.read(
        lambda conn: [dict(row) for row in conn.execute("SELECT id,name FROM roi").fetchall()]
    )
    user_message = json.dumps({
        "routine": description,
        "requested_name": name,
        "available_layers": layers,
        "available_rois": rois,
    })
    reply = await chat(workspace.settings, system, user_message)
    try:
        raw = json.loads(reply.text)
    except json.JSONDecodeError as exc:
        raise GeoLiteError(\n            "invalid_skill_draft", "The model did not return valid JSON.", http_status=502\n        ) from exc
    definition = validate_definition(raw, workspace)
    return {"definition": definition.model_dump(), "model": reply.model}


def save_skill(workspace: Any, raw_definition: dict[str, Any]) -> dict[str, Any]:
    definition = validate_definition(raw_definition, workspace)
    skill_id = uuid.uuid4().hex[:16]

    def persist(conn: Any):
        row = conn.execute(
            "SELECT COALESCE(MAX(version),0) AS version FROM user_skill WHERE name=?",
            (definition.name,),
        ).fetchone()
        version = int(row["version"]) + 1
        conn.execute(
            "INSERT INTO user_skill (id,name,description,version,definition,status) "
            "VALUES (?,?,?,?,?,'active')",
            (skill_id, definition.name, definition.description, version,
             json.dumps(definition.model_dump())),
        )
        return conn.execute(
            "SELECT id,name,description,version,status,created_at,updated_at "
            "FROM user_skill WHERE id=?",
            (skill_id,),
        ).fetchone()

    return dict(workspace.db.write(persist))


def list_skills(workspace: Any) -> list[dict[str, Any]]:
    return workspace.db.read(lambda conn: [
        dict(row) for row in conn.execute(
            """
            SELECT s.id,s.name,s.description,s.version,s.status,s.created_at,s.updated_at
            FROM user_skill s
            JOIN (
                SELECT name, MAX(version) AS version
                FROM user_skill GROUP BY name
            ) latest ON latest.name=s.name AND latest.version=s.version
            ORDER BY s.name COLLATE NOCASE
            """
        ).fetchall()
    ])


def get_skill(workspace: Any, skill_id: str) -> dict[str, Any] | None:
    row = workspace.db.read(lambda conn: conn.execute(
        "SELECT * FROM user_skill WHERE id=?", (skill_id,)
    ).fetchone())
    if row is None:
        return None
    item = dict(row)
    item["definition"] = json.loads(item["definition"])
    return item


def create_skill_run(workspace: Any, skill_id: str) -> tuple[str, dict[str, Any]]:
    skill = get_skill(workspace, skill_id)
    if skill is None:
        raise GeoLiteError("skill_not_found", "Skill was not found.", http_status=404)
    if skill["status"] != "active":
        raise GeoLiteError("skill_disabled", "Skill is disabled.", http_status=409)
    run_id = uuid.uuid4().hex[:16]
    workspace.db.write(lambda conn: conn.execute(
        "INSERT INTO skill_run (id,skill_id,skill_version,status,inputs,result) "
        "VALUES (?,?,?,'pending','{}','{}')",
        (run_id, skill_id, skill["version"]),
    ))
    return run_id, skill


def execute_skill(workspace: Any, run_id: str, skill: dict[str, Any]) -> dict[str, Any]:
    outputs: list[dict[str, Any]] = []
    workspace.db.write(lambda conn: conn.execute(
        "UPDATE skill_run SET status='running' WHERE id=?", (run_id,)
    ))
    try:
        definition = validate_definition(skill["definition"], workspace)
        for step in definition.steps:
            params = step.params
            if step.action == "statistics":
                output = multi_layer_statistics(\n                    workspace, params["layer_ids"], params.get("roi_id")\n                )
            elif step.action == "time_series":
                output = extract_time_series(
                    workspace, params["layer_ids"],\n                    point=params.get("point"), roi_id=params.get("roi_id")
                )
            elif step.action == "calculate_index":
                output = calculate_index(
                    workspace, params["index"], params["red_layer_id"], params["nir_layer_id"],
                    params.get("blue_layer_id"), params.get("soil_factor", 0.5),
                )
            else:
                output = update_layer_style(workspace, params["layer_id"], params["style"])
            outputs.append({"action": step.action, "result": output})
        result = {"skill_id": skill["id"], "version": skill["version"], "steps": outputs}
        workspace.db.write(lambda conn: conn.execute(
            "UPDATE skill_run SET status='succeeded',result=? WHERE id=?",
            (json.dumps(result, default=str), run_id),
        ))
        return result
    except Exception as exc:
        error_code = exc.code if isinstance(exc, GeoLiteError) else "skill_step_failed"
        workspace.db.write(lambda conn: conn.execute(
            "UPDATE skill_run SET status='failed',error_code=? WHERE id=?",
            (error_code, run_id),
        ))
        raise


def list_skill_runs(workspace: Any, skill_id: str) -> list[dict[str, Any]]:
    return workspace.db.read(lambda conn: [
        dict(row) for row in conn.execute(
            "SELECT id,skill_version,status,inputs,result,error_code,created_at "
            "FROM skill_run WHERE skill_id=? ORDER BY created_at DESC LIMIT 100",
            (skill_id,),
        ).fetchall()
    ])
