"""Versioned schema migrations, applied atomically.

Each migration is ``(version, statements)``. The runner applies every
statement of a migration plus its version bookkeeping inside ONE
``BEGIN IMMEDIATE`` transaction; any failure rolls back everything, leaving
schema and recorded version untouched (workspace-storage spec, "Atomic
versioned migrations").

Migration 0001 owns only what the bootstrap change needs: the meta and
settings tables. Later changes append their own migrations — never edit a
shipped one.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from typing import TypeVar

T = TypeVar("T")


@dataclass(frozen=True)
class Migration:
    version: int
    statements: tuple[str, ...]


MIGRATIONS: tuple[Migration, ...] = (
    Migration(
        version=1,
        statements=(
            # Key/value settings mirror for runtime state (workspace.yaml on
            # disk remains the source of truth for file-based settings).
            """
            CREATE TABLE IF NOT EXISTS settings (
                key   TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS migrations_log (
                version    INTEGER PRIMARY KEY,
                applied_at TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """,
        ),
    ),
)

SCHEMA_VERSION = MIGRATIONS[-1].version if MIGRATIONS else 0

_META_DDL = """
CREATE TABLE IF NOT EXISTS geomindlite_meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
)
"""


def run_migrations(conn: sqlite3.Connection, vector_ready: bool) -> int:
    """Bring the schema to the highest version; returns the applied version.

    Idempotent: an up-to-date database takes no DDL at all. The meta table
    is bootstrapped in its own transaction first so version bookkeeping is
    readable before any migration runs. ``vector_ready`` is recorded so the
    workspace remembers which extensions existed at first open.
    """
    conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute(_META_DDL)
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise

    row = conn.execute(
        "SELECT value FROM geomindlite_meta WHERE key = 'schema_version'"
    ).fetchone()
    # index access — the runner must not assume a row_factory is set
    current = int(row[0]) if row is not None else 0
    if current >= SCHEMA_VERSION:
        return current

    for migration in MIGRATIONS:
        if migration.version <= current:
            continue
        conn.execute("BEGIN IMMEDIATE")
        try:
            for statement in migration.statements:
                conn.execute(statement)
            conn.execute(
                "INSERT INTO geomindlite_meta (key, value) VALUES ('schema_version', ?)"
                " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (str(migration.version),),
            )
            conn.execute(
                "INSERT OR IGNORE INTO migrations_log (version) VALUES (?)",
                (migration.version,),
            )
            conn.execute(
                "INSERT INTO geomindlite_meta (key, value) VALUES ('vector_ready', ?)"
                " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                ("1" if vector_ready else "0",),
            )
            conn.execute("COMMIT")
        except BaseException:
            conn.execute("ROLLBACK")
            raise

    return SCHEMA_VERSION
