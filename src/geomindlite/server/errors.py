"""Uniform error envelope (gateway-core spec).

Every failed request returns ``{error: {code, message, detail?}}``.
Validation errors never echo submitted input (audit S-009); unhandled
exceptions become ``internal_error`` + correlation id, with tracebacks
only in server logs.
"""

from __future__ import annotations

import logging
import uuid
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from geomindlite.errors import GeoLiteError

log = logging.getLogger("geomindlite.errors")


def envelope(
    code: str, message: str, detail: Any = None
) -> dict[str, Any]:
    error: dict[str, Any] = {"code": code, "message": message}
    if detail is not None:
        error["detail"] = detail
    return {"error": error}


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(GeoLiteError)
    async def geo_lite_error_handler(
        request: Request, exc: GeoLiteError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=exc.http_status, content=exc.envelope()
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        # Strip input/ctx — field locations and messages only (S-009).
        fields = [
            {
                "loc": list(err.get("loc", [])),
                "msg": err.get("msg", ""),
                "type": err.get("type", ""),
            }
            for err in exc.errors()
        ]
        return JSONResponse(
            status_code=422,
            content=envelope("validation_error", "Request validation failed.", fields),
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(
        request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        codes = {404: "not_found", 405: "method_not_allowed", 401: "unauthorized"}
        code = codes.get(exc.status_code, "http_error")
        return JSONResponse(
            status_code=exc.status_code,
            content=envelope(code, str(exc.detail)),
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(
        request: Request, exc: Exception
    ) -> JSONResponse:
        correlation_id = uuid.uuid4().hex[:12]
        log.error(
            "unhandled exception on %s %s [cid=%s]",
            request.method,
            request.url.path,
            correlation_id,
            exc_info=exc,
        )
        return JSONResponse(
            status_code=500,
            content=envelope(
                "internal_error",
                "Unexpected server error.",
                {"correlation_id": correlation_id},
            ),
        )
