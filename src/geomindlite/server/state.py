"""Application state: workspace handle + the asyncio single-writer facade.

``read``/``write`` are the ONLY ways routes touch storage: writes serialize
behind the asyncio lock and dispatch to a worker thread, reads dispatch to
a worker thread directly (WAL snapshots serve them without blocking on the
writer) — invariant 6, "blocking calls stay off the event loop".
"""

from __future__ import annotations

import asyncio
import logging
import os
from collections.abc import Callable
from pathlib import Path
from typing import Any, TypeVar

from anyio import to_thread

from geomindlite.server.events import EventBus
from geomindlite.server.jobs import JobRegistry
from geomindlite.workspace import Workspace, open_workspace

log = logging.getLogger("geomindlite.state")

T = TypeVar("T")

WORKSPACE_ENV = "GEOMINDLITE_WORKSPACE"


class AppState:
    def __init__(self) -> None:
        self.workspace: Workspace | None = None
        self._write_lock = asyncio.Lock()
        self.bus = EventBus()
        self.jobs = JobRegistry(self.bus)
        self._embedder_cache: tuple[str, str, bool, object] | None = None

    def embedder_for(self, settings) -> object:
        """Settings-resolved embedder, cached per process (P-072 lesson:
        never construct embedders per request)."""
        key = (
            settings.embedding_provider,
            settings.embedding_model,
            settings.offline,
        )
        if self._embedder_cache is None or self._embedder_cache[:3] != key:
            from geomindlite.embeddings.factory import build_embedder

            self._embedder_cache = (
                key[0],
                key[1],
                key[2],
                build_embedder(settings),
            )
        return self._embedder_cache[3]

    # -- workspace --------------------------------------------------------

    @property
    def workspace_root(self) -> Path | None:
        if self.workspace is not None:
            return self.workspace.root
        raw = os.environ.get(WORKSPACE_ENV, "").strip()
        return Path(raw) if raw else None

    async def install_workspace(self, workspace: Workspace) -> None:
        async with self._write_lock:
            self.workspace = workspace
        await self.jobs.configure(workspace.db)

    async def ensure_workspace(self) -> Workspace:
        """Open the workspace on first use (env-configured path)."""
        if self.workspace is not None:
            return self.workspace
        async with self._write_lock:
            if self.workspace is not None:
                return self.workspace
            root = self.workspace_root
            if root is None:
                raise RuntimeError("no workspace configured")
            workspace = await to_thread.run_sync(open_workspace, root)
            self.workspace = workspace
            await self.jobs.configure(workspace.db)
            log.info("workspace opened: %s", workspace.root)
            return workspace

    # -- storage facade ---------------------------------------------------

    async def read(self, fn: Callable[[Any], T]) -> T:
        workspace = await self.ensure_workspace()
        return await to_thread.run_sync(workspace.db.read, fn)

    async def write(self, fn: Callable[[Any], T]) -> T:
        workspace = await self.ensure_workspace()
        async with self._write_lock:
            return await to_thread.run_sync(workspace.db.write, fn)

    # -- lifecycle --------------------------------------------------------

    async def startup(self) -> None:
        self.bus.attach_loop()
        root = self.workspace_root
        if root is not None and (Path(root) / "geomindlite.sqlite3").is_file():
            try:
                await self.ensure_workspace()
            except Exception:  # noqa: BLE001 — workspace errors surface via /health
                log.exception("workspace failed to open at startup")

    async def shutdown(self) -> None:
        await self.jobs.shutdown()
        if self.workspace is not None:
            await to_thread.run_sync(self.workspace.db.close)
            self.workspace = None
