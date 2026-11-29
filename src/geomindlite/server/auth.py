"""Optional bearer token for /api/v1 (gateway-core security defaults).

When ``GEOMINDLITE_API_TOKEN`` is set, every /api/v1 route (health exempt)
requires ``Authorization: Bearer <token>``. Comparison is constant-time.
"""

from __future__ import annotations

import os
import secrets

from fastapi import Request

from geomindlite.errors import GeoLiteError


async def require_token(request: Request) -> None:
    expected = os.environ.get("GEOMINDLITE_API_TOKEN", "").strip()
    if not expected:
        return
    header = request.headers.get("authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not secrets.compare_digest(token, expected):
        raise GeoLiteError(
            "unauthorized",
            "A valid bearer token is required.",
            http_status=401,
        )
