"""Asset inspection routes (document-ingest spec)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request

from geomindlite.errors import GeoLiteError
from geomindlite.ingest.store import get_asset, list_assets, soft_delete_asset
from geomindlite.server.state import AppState

router = APIRouter(prefix="/assets", tags=["assets"])


def _require_workspace(request: Request) -> AppState:
    state: AppState = request.app.state.core
    if state.workspace is None:
        raise GeoLiteError(
            "workspace_not_configured", "Create a workspace first.",
            http_status=409,
        )
    return state


@router.get("")
async def list_all(
    request: Request,
    include_deleted: bool = False,
    limit: int = 100,
    offset: int = 0,
) -> dict[str, Any]:
    state = _require_workspace(request)
    assets = await state.read(
        lambda conn: list_assets(
            conn,
            include_deleted=include_deleted,
            limit=min(limit, 500),
            offset=offset,
        )
    )
    return {"assets": assets}


@router.get("/{asset_id}")
async def detail(asset_id: str, request: Request) -> dict[str, Any]:
    state = _require_workspace(request)
    asset = await state.read(lambda conn: get_asset(conn, asset_id))
    if asset is None:
        raise GeoLiteError(
            "asset_not_found", f"No asset {asset_id}.", http_status=404
        )
    return asset


@router.delete("/{asset_id}")
async def delete(asset_id: str, request: Request) -> dict[str, Any]:
    state = _require_workspace(request)
    await state.write(lambda conn: soft_delete_asset(conn, asset_id))
    return {"deleted": asset_id}
