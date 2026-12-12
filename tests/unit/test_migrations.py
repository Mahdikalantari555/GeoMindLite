"""Atomic migrations: apply-all, rollback-on-failure, idempotent re-open."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

import geomindlite.storage.migrations as mod
from geomindlite.storage.migrations import (
    MIGRATIONS,
    SCHEMA_VERSION,
    Migration,
    run_migrations,
)


def _new_db(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.isolation_level = None
    return conn


def test_fresh_database_applies_all_migrations(tmp_path: Path) -> None:
    conn = _new_db(tmp_path / "t.sqlite3")
    version = run_migrations(conn, vector_ready=True)
    assert version == SCHEMA_VERSION == MIGRATIONS[-1].version
    row = conn.execute(
        "SELECT value FROM geomindlite_meta WHERE key='schema_version'"
    ).fetchone()
    assert row[0] == str(SCHEMA_VERSION)
    # Settings and durable background jobs are available on fresh workspaces.
    conn.execute("INSERT INTO settings (key, value) VALUES ('a', 'b')")
    columns = {row[1] for row in conn.execute("PRAGMA table_info(background_job)")}
    assert {"job_id", "status", "result", "created_at", "updated_at", "parent_run_id"} <= columns
    approval_columns = {
        row[1] for row in conn.execute("PRAGMA table_info(agent_approval)")
    }
    assert {
        "id", "run_id", "tool_name", "summary", "status", "created_at", "resolved_at"
    } <= approval_columns


def test_reopen_is_idempotent(tmp_path: Path) -> None:
    path = tmp_path / "t.sqlite3"
    conn = _new_db(path)
    run_migrations(conn, vector_ready=True)
    # marker proves no DDL runs again
    conn.execute(
        "INSERT INTO geomindlite_meta (key, value) VALUES ('canary', '1')"
    )
    version = run_migrations(conn, vector_ready=True)
    assert version == SCHEMA_VERSION
    canary = conn.execute(
        "SELECT value FROM geomindlite_meta WHERE key='canary'"
    ).fetchone()
    assert canary[0] == "1"


def test_failed_migration_rolls_back_version_and_ddl(tmp_path: Path) -> None:
    path = tmp_path / "t.sqlite3"
    conn = _new_db(path)
    run_migrations(conn, vector_ready=False)
    current = SCHEMA_VERSION

    bad = Migration(
        version=current + 1,
        statements=(
            "CREATE TABLE should_roll_back (id INTEGER PRIMARY KEY)",
            "INSERT INTO no_such_table VALUES (1)",  # fails mid-migration
        ),
    )
    saved = mod.MIGRATIONS
    saved_top = mod.SCHEMA_VERSION
    mod.MIGRATIONS = (*saved, bad)
    mod.SCHEMA_VERSION = bad.version
    try:
        with pytest.raises(sqlite3.Error):
            mod.run_migrations(conn, vector_ready=False)
    finally:
        mod.MIGRATIONS = saved
        mod.SCHEMA_VERSION = saved_top

    # version unchanged and no partial DDL
    row = conn.execute(
        "SELECT value FROM geomindlite_meta WHERE key='schema_version'"
    ).fetchone()
    assert row[0] == str(current)
    tables = {
        r[0]
        for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()
    }
    assert "should_roll_back" not in tables
