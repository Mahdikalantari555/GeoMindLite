"""Basemap proxy (scene-acquisition spec): the browser stays gateway-only.

Single allowlisted upstream (OpenTopoMap) — no user-supplied URLs (SSRF-safe).
"""

from __future__ import annotations

import logging

import httpx
from fastapi import APIRouter, Response

from geomindlite.errors import GeoLiteError

log = logging.getLogger("geomindlite.basemap")

router = APIRouter(prefix="/basemap", tags=["basemap"])

_UPSTREAM = "https://tile.opentopomap.org/{z}/{x}/{y}.png"
_TIMEOUT = 10.0
_HEADERS = {"User-Agent": "GeoMindLite/0.1 (local research tool)"}


@router.get("/{z}/{x}/{y}.png")
async def basemap_tile(z: int, x: int, y: int) -> Response:
    if not (0 <= z <= 17):
        raise GeoLiteError(
            "invalid_tile", "z must be within 0..17.", http_status=400
        )
    url = _UPSTREAM.format(z=z, x=x, y=y)
    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT, headers=_HEADERS) as client:
            response = await client.get(url)
    except httpx.HTTPError as exc:
        log.warning("basemap fetch failed: %r", exc)
        raise GeoLiteError(
            "basemap_unavailable",
            "Upstream basemap tiles are unreachable.",
            http_status=502,
        ) from exc
    if response.status_code != 200:
        log.warning("basemap upstream status %s", response.status_code)
        raise GeoLiteError(
            "basemap_unavailable",
            f"Upstream returned HTTP {response.status_code}.",
            http_status=502,
        )
    return Response(
        content=response.content,
        media_type="image/png",
        headers={"Cache-Control": "public, max-age=3600"},
    )
