"""Package-level error type shared by storage and server layers.

The gateway maps these onto the uniform envelope
``{error: {code, message, detail?}}`` (gateway-core spec).
"""

from __future__ import annotations

from typing import Any


class GeoLiteError(Exception):
    """A typed, client-safe error with a stable machine-readable code.

    ``message`` and ``detail`` are safe to return to clients; raw exception
    internals must stay in server logs (gateway-core redaction scenarios).
    """

    def __init__(
        self,
        code: str,
        message: str,
        *,
        http_status: int = 400,
        detail: Any = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status
        self.detail = detail

    def envelope(self) -> dict[str, Any]:
        error: dict[str, Any] = {"code": self.code, "message": self.message}
        if self.detail is not None:
            error["detail"] = self.detail
        return {"error": error}


class WorkspaceExistsError(GeoLiteError):
    def __init__(self, message: str) -> None:
        super().__init__("workspace_exists", message, http_status=409)


class WorkspaceNotConfiguredError(GeoLiteError):
    def __init__(self, message: str = "No workspace has been created yet.") -> None:
        super().__init__("workspace_not_configured", message, http_status=409)


class StorageUnavailableError(GeoLiteError):
    def __init__(self, message: str) -> None:
        super().__init__("storage_unavailable", message, http_status=500)
