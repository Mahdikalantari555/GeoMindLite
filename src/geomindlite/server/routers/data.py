"""Scene routes: search, download (202 job), registry, tiles, basemap."""

from __future__ import annotations

import hashlib
import json
from functools import partial
from pathlib import Path
from typing import Any

from anyio import to_thread
from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, ConfigDict

from geomindlite.errors import GeoLiteError
from geomindlite.scenes.adapter import SENSORS, build_adapter
from geomindlite.scenes.service import run_download
from geomindlite.server.state import AppState

router = APIRouter(prefix="/data", tags=["data"])


class SearchBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    roi_id: str
    sensor: str
    date_from: str
    date_to: str


class DownloadBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    roi_id: str
    sensor: str
    date_from: str
    date_to: str
    scene_id: str


def _require_state(request: Request) -> AppState:
    state: AppState = request.app.state.core
    if state.workspace is None:
        raise GeoLiteError(
            "workspace_not_configured", "Create a workspace first.",
            http_status=409,
        )
    return state


async def _get_roi(state: AppState, roi_id: str) -> dict[str, Any]:
    def query(conn):
        row = conn.execute(
            "SELECT id, name, geometry FROM roi WHERE id = ?", (roi_id,)
        ).fetchone()
        if row is None:
            raise GeoLiteError(
                "roi_not_found", f"No ROI {roi_id}.", http_status=404
            )
        return {
            "id": row["id"],
            "name": row["name"],
            "geometry": json.loads(row["geometry"]),
        }

    return await state.read(query)


def _adapter_for(state: AppState, sensor: str):
    """Live adapter; tests inject state.fake_scenes_adapter (sensor-matched)."""
    fake = getattr(state, "fake_scenes_adapter", None)
    if fake is not None and sensor == fake.sensor:
        return fake
    return build_adapter(sensor, state.workspace.root / "cache" / "stac")


@router.post("/search")
async def search(body: SearchBody, request: Request) -> dict[str, Any]:
    state = _require_state(request)
    roi = await _get_roi(state, body.roi_id)
    adapter = _adapter_for(state, body.sensor)

    def run():
        scenes = adapter.search(roi["geometry"], (body.date_from, body.date_to))
        return [
            {
                "scene_id": s.scene_id,
                "date": s.date,
                "cloud_cover": s.cloud_cover,
                "sensor": s.sensor or body.sensor,
            }
            for s in scenes
        ]

    scenes = await to_thread.run_sync(run)
    return {"scenes": scenes}


@router.post("/download", status_code=202)
async def download(body: DownloadBody, request: Request) -> dict[str, Any]:
    state = _require_state(request)
    roi = await _get_roi(state, body.roi_id)
    adapter = _adapter_for(state, body.sensor)

    async def run(handle) -> dict[str, Any]:
        registration = await run_download(
            state.workspace,
            adapter,
            body.sensor,
            body.roi_id,
            roi["geometry"],
            (body.date_from, body.date_to),
            body.scene_id,
            on_progress=handle.set_progress,
        )
        return {
            "scene_id": registration.scene_id,
            "digest": registration.digest,
            "asset_id": registration.asset_id,
            "revision_id": registration.revision_id,
            "reused": registration.reused,
        }

    return {"job_id": await state.jobs.submit("scene-download", run)}


@router.get("/scenes")
async def list_scenes(request: Request, roi_id: str | None = None) -> dict[str, Any]:
    state = _require_state(request)

    def query(conn):
        sql = (
            "SELECT id, roi_id, sensor, scene_id, scene_date, cloud_cover,"
            " directory, digest, asset_id, revision_id, created_at FROM scene"
        )
        params: tuple = ()
        if roi_id:
            sql += " WHERE roi_id = ?"
            params = (roi_id,)
        sql += " ORDER BY created_at DESC"
        rows = conn.execute(sql, params).fetchall()
        return [
            {
                "id": row["id"],
                "roi_id": row["roi_id"],
                "sensor": row["sensor"],
                "scene_id": row["scene_id"],
                "date": row["scene_date"],
                "cloud_cover": row["cloud_cover"],
                "directory": row["directory"],
                "digest": row["digest"],
                "asset_id": row["asset_id"],
                "revision_id": row["revision_id"],
                "created_at": row["created_at"],
            }
            for row in rows
        ]

    return {"scenes": await state.read(query)}


@router.get("/tiles/{scene_row_id}/{z}/{x}/{y}.png")
async def tile(
    scene_row_id: str, z: int, x: int, y: int, request: Request, bands: str = "red,green,blue"
) -> Response:
    state = _require_state(request)

    def query(conn):
        row = conn.execute(
            "SELECT directory, digest FROM scene WHERE id = ?", (scene_row_id,)
        ).fetchone()
        if row is None:
            raise GeoLiteError(
                "scene_not_found", f"No scene {scene_row_id}.", http_status=404
            )
        return {"directory": Path(row["directory"]), "digest": row["digest"]}

    scene = await state.read(query)
    band_names = [b.strip() for b in bands.split(",") if b.strip()][:3]
    band_paths = [scene["directory"] / f"{name}.tif" for name in band_names]
    missing = [p.name for p in band_paths if not p.is_file()]
    if missing:
        raise GeoLiteError(
            "band_missing",
            f"Bands not present in scene directory: {missing}",
            http_status=404,
        )
    cache_dir = state.workspace.root / "cache" / "tiles"
    png = await to_thread.run_sync(
        partial(_render, band_paths, z, x, y, cache_dir, scene["digest"])
    )
    return Response(content=png, media_type="image/png",
                    headers={"Cache-Control": "public, max-age=86400"})


@router.get("/layers/{layer_id}/tiles/{z}/{x}/{y}.png")
async def layer_tile(
    layer_id: str, z: int, x: int, y: int, request: Request
) -> Response:
    state = _require_state(request)
    from geomindlite.analysis import _safe_path, get_layer

    layer = await state.read(lambda conn: get_layer(conn, layer_id))
    if layer is None:
        raise GeoLiteError("layer_not_found", "Layer was not found.", http_status=404)

    if layer["style"].get("renderer") == "rgb":
        bands = layer["style"].get("rgb_bands", [])
        def sibling_paths(conn):
            rows = conn.execute(
                "SELECT band,source_path FROM layer WHERE scene_row_id=? AND band IN (?,?,?)",
                (layer["scene_row_id"], *bands),
            ).fetchall()
            by_band = {row["band"]: row["source_path"] for row in rows}
            if any(band not in by_band for band in bands):
                raise GeoLiteError(
                    "rgb_band_missing",
                    "One or more RGB bands are unavailable.",
                    http_status=404,
                )
            return [by_band[band] for band in bands]
        raw_paths = await state.read(sibling_paths)
    else:
        raw_paths = [layer["source_path"]]

    paths = await to_thread.run_sync(
        lambda: [_safe_path(state.workspace, raw) for raw in raw_paths]
    )
    style_key = json.dumps(layer["style"], sort_keys=True)
    cache_key = hashlib.sha256((layer["digest"] + style_key).encode()).hexdigest()
    from geomindlite.scenes.tiler import render_tile
    png = await to_thread.run_sync(
        partial(
            render_tile, paths, z, x, y,
            cache_dir=state.workspace.root / "cache" / "tiles",
            cache_key=cache_key,
            style=layer["style"],
        )
    )
    return Response(
        content=png, media_type="image/png",
        headers={"Cache-Control": "no-cache"},
    )


def _render(band_paths, z, x, y, cache_dir, digest) -> bytes:
    from geomindlite.scenes.tiler import render_tile

    return render_tile(
        band_paths, z, x, y, cache_dir=cache_dir, cache_key=digest
    )


@router.get("/sensors")
async def sensors() -> dict[str, Any]:
    return {"sensors": sorted(SENSORS)}
