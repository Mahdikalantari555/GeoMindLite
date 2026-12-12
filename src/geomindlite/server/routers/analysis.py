"""Layer catalogue and deterministic raster-analysis HTTP API."""

from __future__ import annotations

import json
from typing import Any, Literal

from anyio import to_thread
from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, ConfigDict, Field, model_validator

from geomindlite.analysis import (
    calculate_index,
    delete_layer,
    extract_time_series,
    get_layer,
    layer_bounds,
    list_layers,
    multi_layer_statistics,
    rename_layer,
    update_layer_style,
)
from geomindlite.errors import GeoLiteError
from geomindlite.server.state import AppState

router = APIRouter(tags=["analysis"])


def _state(request: Request) -> AppState:
    state: AppState = request.app.state.core
    if state.workspace is None:
        raise GeoLiteError("workspace_not_configured", "Create a workspace first.", http_status=409)
    return state


class StatisticsBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    layer_ids: list[str] = Field(min_length=1, max_length=50)
    roi_id: str | None = None


class TimeSeriesBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    layer_ids: list[str] = Field(min_length=1, max_length=500)
    point: list[float] | None = Field(default=None, min_length=2, max_length=2)
    roi_id: str | None = None

    @model_validator(mode="after")
    def validate_target(self):
        if (self.point is None) == (self.roi_id is None):
            raise ValueError("Provide exactly one point or roi_id.")
        return self


class IndexBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    index: Literal["ndvi", "savi", "evi"]
    red_layer_id: str
    nir_layer_id: str
    blue_layer_id: str | None = None
    soil_factor: float = Field(default=0.5, ge=0, le=1)


class RenameLayerBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=120)


class StyleBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    style: dict[str, Any]


@router.get("/layers")
async def layers(request: Request):
    state = _state(request)
    return {"layers": await state.read(list_layers)}


@router.get("/layers/{layer_id}")
async def layer_detail(layer_id: str, request: Request):
    state = _state(request)
    item = await state.read(lambda conn: get_layer(conn, layer_id))
    if item is None:
        raise GeoLiteError("layer_not_found", "Layer was not found.", http_status=404)
    return item


@router.patch("/layers/{layer_id}")
async def rename_layer_route(layer_id: str, body: RenameLayerBody, request: Request):
    state = _state(request)
    return await to_thread.run_sync(
        lambda: rename_layer(state.workspace, layer_id, body.name)
    )


@router.delete("/layers/{layer_id}")
async def delete_layer_route(layer_id: str, request: Request):
    state = _state(request)
    return await to_thread.run_sync(lambda: delete_layer(state.workspace, layer_id))


@router.get("/layers/{layer_id}/bounds")
async def layer_bounds_route(layer_id: str, request: Request):
    state = _state(request)
    return await to_thread.run_sync(lambda: layer_bounds(state.workspace, layer_id))


@router.patch("/layers/{layer_id}/style")
async def layer_style(layer_id: str, body: StyleBody, request: Request):
    state = _state(request)
    return await to_thread.run_sync(
        lambda: update_layer_style(state.workspace, layer_id, body.style)
    )


@router.post("/analysis/statistics", status_code=202)
async def statistics(body: StatisticsBody, request: Request):
    state = _state(request)

    async def run(handle):
        handle.set_progress(0.1, "statistics")
        result = await to_thread.run_sync(
            lambda: multi_layer_statistics(
                state.workspace, body.layer_ids, body.roi_id,
                cancel_check=handle.raise_if_cancelled,
            )
        )
        handle.set_progress(1.0, "complete")
        return result

    return {"job_id": await state.jobs.submit("layer-statistics", run)}


@router.post("/analysis/time-series", status_code=202)
async def time_series(body: TimeSeriesBody, request: Request):
    state = _state(request)

    async def run(handle):
        handle.set_progress(0.1, "sampling")
        result = await to_thread.run_sync(
            lambda: extract_time_series(
                state.workspace, body.layer_ids, point=body.point, roi_id=body.roi_id,
                cancel_check=handle.raise_if_cancelled,
            )
        )
        handle.set_progress(1.0, "complete")
        return result

    return {"job_id": await state.jobs.submit("layer-time-series", run)}


@router.post("/analysis/index", status_code=202)
async def index(body: IndexBody, request: Request):
    state = _state(request)

    async def run(handle):
        handle.set_progress(0.05, "validating-input-grids")
        result = await to_thread.run_sync(
            lambda: calculate_index(
                state.workspace, body.index, body.red_layer_id, body.nir_layer_id,
                body.blue_layer_id, body.soil_factor,
                cancel_check=handle.raise_if_cancelled,
            )
        )
        handle.set_progress(1.0, "complete")
        return result

    return {"job_id": await state.jobs.submit("raster-index", run)}


@router.get("/analysis/runs")
async def analysis_runs(request: Request, limit: int = Query(default=50, ge=1, le=200)):
    state = _state(request)
    rows = await state.read(lambda conn: [
        dict(row) for row in conn.execute(
            "SELECT id,kind,parameters,result,created_at FROM analysis_run "
            "ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
    ])
    for row in rows:
        row["parameters"] = json.loads(row["parameters"])
        row["result"] = json.loads(row["result"])
    return {"runs": rows}


@router.get("/analysis/runs/{run_id}")
async def analysis_run_detail(run_id: str, request: Request):
    state = _state(request)
    row = await state.read(lambda conn: conn.execute(
        "SELECT id,kind,parameters,result,created_at FROM analysis_run WHERE id=?",
        (run_id,),
    ).fetchone())
    if row is None:
        raise GeoLiteError("analysis_run_not_found", "Analysis run was not found.", http_status=404)
    item = dict(row)
    item["parameters"] = json.loads(item["parameters"])
    item["result"] = json.loads(item["result"])
    return item
