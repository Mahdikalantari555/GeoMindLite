"""Managed desktop sidecar entrypoint.

Writes exactly one JSON readiness record to stdout after the HTTP server is
ready. Application logs remain on stderr so the Tauri host can safely parse
the bootstrap line.
"""

from __future__ import annotations

import asyncio
import json
import os
import secrets
import socket
from typing import Any

import uvicorn


def _bootstrap(port: int, token: str) -> dict[str, str]:
    return {
        "mode": "desktop",
        "apiBaseUrl": f"http://127.0.0.1:{port}",
        "sessionToken": token,
    }


class _ReadyServer(uvicorn.Server):
    def __init__(self, config: uvicorn.Config, bootstrap: dict[str, str]) -> None:
        super().__init__(config)
        self._bootstrap = bootstrap

    async def startup(self, sockets: list[socket.socket] | None = None) -> None:
        await super().startup(sockets=sockets)
        if self.started:
            print(json.dumps(self._bootstrap, separators=(",", ":")), flush=True)


def main() -> None:
    token = secrets.token_urlsafe(32)
    os.environ["GEOMINDLITE_API_TOKEN"] = token
    os.environ["GEOMINDLITE_CORS_ORIGINS"] = ",".join(
        origin.strip()
        for origin in os.environ.get(
            "GEOMINDLITE_CORS_ORIGINS",
            "tauri://localhost,http://tauri.localhost",
        ).split(",")
        if origin.strip()
    )

    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    listener.bind(("127.0.0.1", 0))
    listener.listen(128)
    port = int(listener.getsockname()[1])

    # Import after setting the per-launch token and CORS policy.
    from geomindlite.server.app import app

    config = uvicorn.Config(
        app,
        host="127.0.0.1",
        port=port,
        log_level="warning",
        access_log=False,
    )
    server = _ReadyServer(config, _bootstrap(port, token))
    try:
        asyncio.run(server.serve(sockets=[listener]))
    finally:
        listener.close()


if __name__ == "__main__":
    main()
