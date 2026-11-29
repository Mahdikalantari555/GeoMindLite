"""ROI registry routes (scene-acquisition spec)."""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field

from geomindlite.errors import GeoLiteError

router = APIRouter(prefix="/rois", tags=["rois"])


class RoiBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=200)
    geometry: dict


def _validate_geometry(geometry: dict) -> None:
    try:
        from shapely.geometry import shape

        geom = shape(geometry)
    except Exception as exc:
        raise GeoLiteError(
            "invalid_geometry", f"Not valid GeoJSON geometry: {exc}",
            http_status=400,
        ) from exc
    if geom.geom_type not in ("Polygon", "MultiPolygon") or geom.is_empty:
        raise GeoLiteError(
            "invalid_geometry",
            "ROI geometry must be a non-empty (Multi)Polygon.",
            http_status=400,
        )


@router.post("")
async def create_roi(body: RoiBody, request: Request) -> dict[str, Any]:
    _validate_geometry(body.geometry)
    state = request.app.state.core

    def persist(conn) -> str:
        import uuid

        roi_id = uuid.uuid4().hex[:16]
        conn.execute(
            "INSERT INTO roi (id, name, geometry) VALUES (?, ?, ?)",
            (roi_id, body.name, json.dumps(body.geometry)),
        )
        return roi_id

    roi_id = await state.write(persist)
    return {"id": roi_id, "name": body.name, "geometry": body.geometry}


@router.get("")
async def list_rois(request: Request) -> dict[str, Any]:
    state = request.app.state.core

    def query(conn):
        rows = conn.execute(
            "SELECT id, name, geometry, created_at FROM roi"
            " ORDER BY created_at DESC, id DESC"
        ).fetchall()
        return [
            {
                "id": row["id"],
                "name": row["name"],
                "geometry": json.loads(row["geometry"]),
                "created_at": row["created_at"],
            }
            for row in rows
        ]

    rois = await state.read(query)
    return {"rois": rois}


@router.delete("/{roi_id}")
async def delete_roi(roi_id: str, request: Request) -> dict[str, Any]:
    state = request.app.state.core

    def persist(conn) -> None:
        cursor = conn.execute("DELETE FROM roi WHERE id = ?", (roi_id,))
        if cursor.rowcount == 0:
            raise GeoLiteError(
                "roi_not_found", f"No ROI {roi_id}.", http_status=404
            )

    await state.write(persist)
    return {"deleted": roi_id}
