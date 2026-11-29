"""Workspace lifecycle: one active workspace = SQLite DB + objects + settings."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from geomindlite.config import (
    WorkspaceSettings,
    load_settings,
    save_settings,
)
from geomindlite.errors import WorkspaceExistsError, WorkspaceNotConfiguredError
from geomindlite.storage.database import Database, open_database
from geomindlite.storage.objects import ObjectStore

DB_FILENAME = "geomindlite.sqlite3"
OBJECTS_DIRNAME = "objects"


@dataclass
class Workspace:
    """The active workspace: paths, database handle, object store, settings."""

    root: Path
    db: Database
    objects: ObjectStore
    settings: WorkspaceSettings

    @property
    def db_path(self) -> Path:
        return self.root / DB_FILENAME

    def reload_settings(self) -> WorkspaceSettings:
        self.settings = load_settings(self.root)
        return self.settings

    def persist_settings(self) -> None:
        save_settings(self.settings, self.root)

    def status(self) -> dict[str, object]:
        payload: dict[str, object] = {
            "configured": True,
            "path": str(self.root),
            "db": self.db.status(),
        }
        return payload


def db_path_for(root: Path) -> Path:
    return root / DB_FILENAME


def create_workspace(root: Path, *, overwrite_ok: bool = False) -> Workspace:
    """Create a fresh workspace at ``root``.

    Refuses to touch an existing GeoMindLite database unless
    ``overwrite_ok`` (workspace-storage spec: refuse ambiguous creation).
    Creating inside a non-empty-but-unrelated directory is fine.
    """
    root = Path(root).expanduser().resolve()
    existing = db_path_for(root)
    if existing.is_file() and not overwrite_ok:
        raise WorkspaceExistsError(
            f"A GeoMindLite workspace already exists at {root}; "
            "pass overwrite_ok to replace it."
        )
    root.mkdir(parents=True, exist_ok=True)
    if existing.is_file():
        existing.unlink()
        for suffix in ("-wal", "-shm"):
            Path(str(existing) + suffix).unlink(missing_ok=True)

    db = open_database(existing)
    workspace = Workspace(
        root=root,
        db=db,
        objects=ObjectStore(root / OBJECTS_DIRNAME),
        settings=WorkspaceSettings(),
    )
    workspace.persist_settings()
    return workspace


def open_workspace(root: Path) -> Workspace:
    """Open an existing workspace; migrations run idempotently."""
    root = Path(root).expanduser().resolve()
    existing = db_path_for(root)
    if not existing.is_file():
        raise WorkspaceNotConfiguredError(
            f"No GeoMindLite workspace at {root}."
        )
    db = open_database(existing)
    return Workspace(
        root=root,
        db=db,
        objects=ObjectStore(root / OBJECTS_DIRNAME),
        settings=load_settings(root),
    )


def workspace_state(root: Path | None) -> dict[str, object]:
    """Report workspace status WITHOUT creating anything on disk."""
    if root is None or not db_path_for(Path(root).expanduser()).is_file():
        return {"configured": False}
    workspace = open_workspace(root)
    return workspace.status()
