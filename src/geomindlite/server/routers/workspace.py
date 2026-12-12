"""Project lifecycle + settings routes (legacy /workspace API path)."""

from __future__ import annotations

from functools import partial
from pathlib import Path
from typing import Any

from anyio import to_thread
from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field

from geomindlite.config import (
    LLM_KEY_ENV_RE,
    public_settings,
    settings_update_from_payload,
)
from geomindlite.errors import GeoLiteError, WorkspaceNotConfiguredError
from geomindlite.server.state import AppState
from geomindlite.workspace import Workspace, create_workspace

router = APIRouter(prefix="/workspace", tags=["project"])


class CreateWorkspaceBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str = Field(min_length=1)
    overwrite_ok: bool = False


class SettingsUpdateBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    llm_provider: str | None = None
    llm_model_id: str | None = None
    llm_api_base_url: str | None = None
    llm_api_key_env: str | None = None
    embedding_provider: str | None = None
    embedding_model: str | None = None
    offline: bool | None = None
    llm_api_key: str | None = None


def _state(request: Request) -> AppState:
    return request.app.state.core


def _require_workspace(request: Request) -> Workspace:
    workspace = _state(request).workspace
    if workspace is None:
        raise WorkspaceNotConfiguredError()
    return workspace


@router.post("")
async def create(body: CreateWorkspaceBody, request: Request) -> dict[str, Any]:
    """Create and activate a Project; the previously active Project is preserved."""
    state = _state(request)
    target = Path(body.path).expanduser().resolve()
    if state.workspace is not None and target == state.workspace.root.resolve():
        raise GeoLiteError(
            "project_already_active",
            "This Project is already active; choose a different directory to create another Project.",
            http_status=409,
        )
    workspace = await to_thread.run_sync(
        partial(create_workspace, target, overwrite_ok=body.overwrite_ok)
    )
    await state.install_workspace(workspace)
    return workspace.status()


@router.get("")
async def status(request: Request) -> dict[str, Any]:
    workspace = _state(request).workspace
    if workspace is None:
        return {"configured": False}
    return workspace.status()


@router.put("/settings")
async def update_settings(
    body: SettingsUpdateBody, request: Request
) -> dict[str, Any]:
    workspace = _require_workspace(request)
    if body.llm_api_key_env is not None and not LLM_KEY_ENV_RE.match(
        body.llm_api_key_env
    ):
        raise GeoLiteError(
            "invalid_key_env",
            "llm_api_key_env must match GEOMINDLITE_[A-Z0-9_]+.",
            http_status=400,
        )
    payload = body.model_dump(exclude_none=True)
    try:
        workspace.settings = settings_update_from_payload(
            payload, workspace.settings
        )
    except ValueError as exc:
        raise GeoLiteError("invalid_settings", str(exc)) from exc
    await to_thread.run_sync(workspace.persist_settings)
    return {"settings": public_settings(workspace.settings).model_dump()}
