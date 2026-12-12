"""User-authored skill draft, approval, execution and audit endpoints."""

from __future__ import annotations

from anyio import to_thread
from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field

from geomindlite.errors import GeoLiteError
from geomindlite.qa.llm import LLMUnavailable
from geomindlite.server.state import AppState
from geomindlite.skills import (
    create_skill_run,
    draft_skill,
    execute_skill,
    get_skill,
    list_skill_runs,
    list_skills,
    save_skill,
    validate_definition,
)

router = APIRouter(prefix="/skills", tags=["skills"])


def _state(request: Request) -> AppState:
    state: AppState = request.app.state.core
    if state.workspace is None:
        raise GeoLiteError("workspace_not_configured", "Create a workspace first.", http_status=409)
    return state


class DraftBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    description: str = Field(min_length=1, max_length=4000)
    name: str | None = Field(default=None, max_length=80)


class SaveBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    definition: dict


@router.get("")
async def skills(request: Request):
    return {"skills": list_skills(_state(request).workspace)}


@router.get("/{skill_id}")
async def skill_detail(skill_id: str, request: Request):
    item = get_skill(_state(request).workspace, skill_id)
    if item is None:
        raise GeoLiteError("skill_not_found", "Skill was not found.", http_status=404)
    return item


@router.post("/draft")
async def skill_draft(body: DraftBody, request: Request):
    try:
        return await draft_skill(_state(request).workspace, body.description, body.name)
    except LLMUnavailable as exc:
        raise GeoLiteError(
            "llm_unavailable", "Configure a working LLM provider before drafting a skill.",
            http_status=503,
        ) from exc


@router.post("/validate")
async def skill_validate(body: SaveBody, request: Request):
    definition = validate_definition(body.definition, _state(request).workspace)
    return {"valid": True, "definition": definition.model_dump()}


@router.post("")
async def skill_save(body: SaveBody, request: Request):
    return save_skill(_state(request).workspace, body.definition)


@router.post("/{skill_id}/run", status_code=202)
async def skill_run(skill_id: str, request: Request):
    state = _state(request)
    run_id, skill = create_skill_run(state.workspace, skill_id)

    async def run(handle):
        handle.set_progress(0.1, "validating-skill")
        result = await to_thread.run_sync(
            lambda: execute_skill(state.workspace, run_id, skill)
        )
        handle.set_progress(1.0, "complete")
        return result

    job_id = await state.jobs.submit("user-skill", run)
    return {"job_id": job_id, "run_id": run_id}


@router.get("/{skill_id}/runs")
async def skill_run_history(skill_id: str, request: Request):
    workspace = _state(request).workspace
    if get_skill(workspace, skill_id) is None:
        raise GeoLiteError("skill_not_found", "Skill was not found.", http_status=404)
    return {"runs": list_skill_runs(workspace, skill_id)}
