"""Production-ish entrypoint: loopback-first, single worker.

Run: ``uv run python -m geomindlite.server`` (or uvicorn with
``geomindlite.server.app:app``). The SQLite single-writer invariant means
ONE uvicorn worker — never scale workers, scale processes-per-workspace is
explicitly out of scope for v1.
"""

from __future__ import annotations

import os

import uvicorn


def main() -> None:
    host = os.environ.get("GEOMINDLITE_HOST", "127.0.0.1")
    port = int(os.environ.get("GEOMINDLITE_PORT", "8000"))
    uvicorn.run(
        "geomindlite.server.app:app",
        host=host,
        port=port,
        workers=1,
        log_level="info",
    )


if __name__ == "__main__":
    main()
