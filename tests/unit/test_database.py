"""Database: single-writer serialization, WAL reader isolation, degraded vec."""

from __future__ import annotations

import sqlite3
import threading
from pathlib import Path

import pytest

from geomindlite.storage.database import Database, _new_connection


def _open(path: Path) -> Database:
    return Database(path=path)


def test_write_serialized_and_atomic(tmp_path: Path) -> None:
    db = _open(tmp_path / "t.sqlite3")
    db.write(
        lambda c: c.execute(
            "CREATE TABLE IF NOT EXISTS counters (n INTEGER NOT NULL)"
        )
    )

    def bump(c, times=50):
        row = c.execute(
            "SELECT COALESCE(SUM(n),0) AS total FROM counters"
        ).fetchone()
        for _ in range(times):
            c.execute("INSERT INTO counters (n) VALUES (1)")
        return row["total"]

    import concurrent.futures

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(lambda _: db.write(bump), range(8)))

    total = db.read(
        lambda c: c.execute("SELECT COUNT(*) AS n FROM counters").fetchone()["n"]
    )
    assert total == 400


def test_reader_sees_snapshot_while_write_open(tmp_path: Path) -> None:
    db = _open(tmp_path / "t.sqlite3")
    db.write(lambda c: c.execute("CREATE TABLE t (v TEXT)"))
    db.write(lambda c: c.execute("INSERT INTO t VALUES ('before')"))

    # Open an independent uncommitted writer transaction (not via db.write).
    raw = _new_connection(db.path)
    raw.execute("BEGIN IMMEDIATE")
    raw.execute("INSERT INTO t VALUES ('uncommitted')")

    # A reader through the store sees the committed snapshot only, without
    # blocking on the open write transaction.
    seen = db.read(
        lambda c: [r["v"] for r in c.execute("SELECT v FROM t").fetchall()]
    )
    assert seen == ["before"]

    raw.execute("COMMIT")
    raw.close()
    seen = db.read(
        lambda c: [r["v"] for r in c.execute("SELECT v FROM t").fetchall()]
    )
    assert sorted(seen) == ["before", "uncommitted"]


def test_write_failure_rolls_back(tmp_path: Path) -> None:
    db = _open(tmp_path / "t.sqlite3")
    db.write(lambda c: c.execute("CREATE TABLE t (v TEXT UNIQUE)"))
    db.write(lambda c: c.execute("INSERT INTO t VALUES ('x')"))

    def bad(c):
        c.execute("INSERT INTO t VALUES ('y')")
        c.execute("INSERT INTO t VALUES ('x')")  # UNIQUE violation

    with pytest.raises(sqlite3.IntegrityError):
        db.write(bad)
    rows = db.read(lambda c: [r["v"] for r in c.execute("SELECT v FROM t")])
    assert rows == ["x"]  # 'y' rolled back with the failed statement


def test_degraded_vector_when_extension_missing(
    tmp_path: Path, monkeypatch
) -> None:
    import sqlite_vec

    def boom(conn):
        raise RuntimeError("sqlite-vec load failed")

    monkeypatch.setattr(sqlite_vec, "load", boom)
    db = _open(tmp_path / "t.sqlite3")
    assert db.vector_ready is False
    assert db.fts_ready is True  # FTS5 ships with CPython's SQLite


def test_close_waits_for_inflight_writer_transaction(tmp_path: Path) -> None:
    db = _open(tmp_path / "close-race.sqlite3")
    entered = threading.Event()
    release = threading.Event()
    closed = threading.Event()

    def write_transaction():
        def hold(conn):
            entered.set()
            assert release.wait(timeout=5)
            conn.execute("CREATE TABLE close_race (value INTEGER)")
        db.write(hold)

    writer = threading.Thread(target=write_transaction)
    writer.start()
    assert entered.wait(timeout=5)

    closer = threading.Thread(target=lambda: (db.close(), closed.set()))
    closer.start()
    assert not closed.wait(timeout=0.05)

    release.set()
    writer.join(timeout=5)
    closer.join(timeout=5)
    assert not writer.is_alive()
    assert not closer.is_alive()
    assert closed.is_set()
