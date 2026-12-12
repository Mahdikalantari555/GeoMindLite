"""Application state: default Project handle + the asyncio single-writer facade.

The public product concept is Project. ``workspace`` remains the internal
storage abstraction and legacy GEOMINDLITE_WORKSPACE stays supported.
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
from geomindlite.workspace import Workspace, create_workspace, open_workspace

log = logging.getLogger("geomindlite.state")

PROJECT_ENV = "GEOMINDLITE_PROJECT"
LEGACY_WORKSPACE_ENV = "GEOMINDLITE_WORKSPACE"
DEFAULT_PROJECT_DIR = Path.home() / ".geomindlite" / "default-project"
DB_FILENAME = "geomindlite.sqlite3"

T = TypeVar("T")


class AppState:
    def __init__(self) -> None:
        self.workspace: Workspace | None = None
        self._write_lock = asyncio.Lock()
        self.bus = EventBus()
        self.jobs = JobRegistry(self.bus)
        self._embedder_cache: tuple[str, str, bool, object] | None = None

    def embedder_for(self, settings) -> object:
        """Settings-resolved embedder, cached per process."""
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

    @property
    def workspace_root(self) -> Path:
        """Project storage path; prefer the new variable, then the legacy one."""
        if self.workspace is not None:
            return self.workspace.root
        raw = os.environ.get(PROJECT_ENV, "").strip()
        if not raw:
            raw = os.environ.get(LEGACY_WORKSPACE_ENV, "").strip()
        return Path(raw).expanduser() if raw else DEFAULT_PROJECT_DIR

    @property
    def is_default_project(self) -> bool:
        if os.environ.get(PROJECT_ENV, "").strip() or os.environ.get(
            LEGACY_WORKSPACE_ENV, ""
        ).strip():
            return False
        return self.workspace_root.resolve() == DEFAULT_PROJECT_DIR.resolve()

    @property
    def project_name(self) -> str:
        return "Default Project" if self.is_default_project else self.workspace_root.name

    async def install_workspace(self, workspace: Workspace) -> None:
        """Activate another Project without deleting the previous one."""
        previous = self.workspace
        if previous is workspace:
            return
        if previous is not None:
            # Finish/cancel work against the old database before switching it.
            await self.jobs.shutdown()
        async with self._write_lock:
            self.workspace = workspace
            await self.jobs.configure(workspace.db)
            if previous is not None:
                await to_thread.run_sync(previous.db.close)
        log.info("active Project changed to: %s", workspace.root)

    async def ensure_workspace(self) -> Workspace:
        """Open an existing Project or initialize it on first use."""
        if self.workspace is not None:
            return self.workspace
        async with self._write_lock:
            if self.workspace is not None:
                return self.workspace
            root = self.workspace_root
            database = root / DB_FILENAME
            if database.is_file():
                workspace = await to_thread.run_sync(open_workspace, root)
            else:
                workspace = await to_thread.run_sync(create_workspace, root)
            self.workspace = workspace
            await self.jobs.configure(workspace.db)
            log.info("Project opened: %s", workspace.root)
            return workspace

    async def read(self, fn: Callable[[Any], T]) -> T:
        workspace = await self.ensure_workspace()
        return await to_thread.run_sync(workspace.db.read, fn)

    async def write(self, fn: Callable[[Any], T]) -> T:
        workspace = await self.ensure_workspace()
        async with self._write_lock:
            return await to_thread.run_sync(workspace.db.write, fn)

    async def startup(self) -> None:
        self.bus.attach_loop()
        try:
            await self.ensure_workspace()
        except Exception:  # noqa: BLE001 — surfaced through /health and startup logs
            log.exception("default Project failed to initialize")

    async def shutdown(self) -> None:
        await self.jobs.shutdown()
        if self.workspace is not None:
            await to_thread.run_sync(self.workspace.db.close)
            self.workspace = None
