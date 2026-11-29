"""SQLite engine: WAL + FTS5 + sqlite-vec readiness, atomic migrations.

Single-writer discipline (workspace-storage spec): one dedicated writer
connection guarded by a threading lock; every write transaction is explicit
(``BEGIN IMMEDIATE`` … ``COMMIT``). Readers use short-lived per-call
connections so WAL snapshots serve them while a write transaction is open —
never on the writer's connection (GeoMind audit M-052: never retry mid-
transaction without rollback; here a failure rolls back before raising).

Migrations (audit M-050): each migration's DDL and its version bookkeeping
commit inside ONE transaction — no ``executescript`` implicit commits.
"""

from __future__ import annotations

import contextlib
import sqlite3
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, TypeVar

from geomindlite.errors import StorageUnavailableError
from geomindlite.storage.migrations import run_migrations

T = TypeVar("T")

_BUSY_TIMEOUT_MS = 5_000


def _probe_fts5(conn: sqlite3.Connection) -> bool:
    try:
        conn.execute("CREATE VIRTUAL TABLE temp._fts_probe USING fts5(x)")
        conn.execute("DROP TABLE temp._fts_probe")
    except sqlite3.Error:
        return False
    return True


def _load_sqlite_vec(conn: sqlite3.Connection) -> bool:
    try:
        import sqlite_vec

        sqlite_vec.load(conn)
    except Exception:  # noqa: BLE001 — degraded mode is specified behavior
        return False
    return True


def _new_connection(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(path, timeout=_BUSY_TIMEOUT_MS / 1000)
    conn.row_factory = sqlite3.Row
    conn.isolation_level = None  # explicit transaction control
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute(f"PRAGMA busy_timeout = {_BUSY_TIMEOUT_MS}")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA synchronous = NORMAL")
    return conn


def _writer_connection(path: Path) -> sqlite3.Connection:
    """Writer connection: shared across worker threads behind _write_lock.

    ``check_same_thread=False`` is safe here — every use of this connection
    is serialized by ``Database._write_lock`` (single-writer invariant).
    """
    conn = sqlite3.connect(
        path, timeout=_BUSY_TIMEOUT_MS / 1000, check_same_thread=False
    )
    conn.row_factory = sqlite3.Row
    conn.isolation_level = None
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute(f"PRAGMA busy_timeout = {_BUSY_TIMEOUT_MS}")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA synchronous = NORMAL")
    return conn


@dataclass
class Database:
    """Workspace database handle. All access is via :meth:`read`/:meth:`write`.

    Readiness flags are probed per connection; ``vector_ready``/``fts_ready``
    reflect the writer connection at open time and are the workspace-wide
    report (full vs degraded search readiness).
    """

    path: Path
    _writer: sqlite3.Connection = field(repr=False, init=False)
    _write_lock: threading.Lock = field(
        repr=False, default_factory=threading.Lock, init=False
    )
    fts_ready: bool = field(default=False, init=False)
    vector_ready: bool = field(default=False, init=False)
    schema_version: int = field(default=0, init=False)

    def __post_init__(self) -> None:
        self._writer = _writer_connection(self.path)
        self.fts_ready = _probe_fts5(self._writer)
        self.vector_ready = _load_sqlite_vec(self._writer)
        try:
            self.schema_version = run_migrations(self._writer, self.vector_ready)
        except sqlite3.Error as exc:
            self._writer.close()
            raise StorageUnavailableError(f"migration failed: {exc}") from exc

    # -- access -----------------------------------------------------------

    def read(self, fn: Callable[[sqlite3.Connection], T]) -> T:
        """Run ``fn`` on a short-lived read connection (WAL snapshot)."""
        conn = _new_connection(self.path)
        try:
            return fn(conn)
        finally:
            conn.close()

    def write(self, fn: Callable[[sqlite3.Connection], T]) -> T:
        """Run ``fn`` on the single writer connection, commit on success.

        ``fn`` executes inside the caller's transaction frame: BEGIN is open
        when it runs, and any exception rolls back before propagating.
        """
        with self._write_lock:
            conn = self._writer
            try:
                conn.execute("BEGIN IMMEDIATE")
                result = fn(conn)
                conn.execute("COMMIT")
            except BaseException:
                with contextlib.suppress(sqlite3.Error):
                    conn.execute("ROLLBACK")
                raise
            return result

    def close(self) -> None:
        self._writer.close()

    # -- introspection ----------------------------------------------------

    def meta_get(self, key: str) -> Any:
        return self.read(
            lambda c: c.execute(
                "SELECT value FROM geomindlite_meta WHERE key = ?", (key,)
            ).fetchone()
        )

    def status(self) -> dict[str, Any]:
        return {
            "path": str(self.path),
            "schema_version": self.schema_version,
            "fts_ready": self.fts_ready,
            "vector_ready": self.vector_ready,
        }


def open_database(path: Path) -> Database:
    """Open (creating if needed) a workspace database, migrations applied."""
    path.parent.mkdir(parents=True, exist_ok=True)
    return Database(path=path)
