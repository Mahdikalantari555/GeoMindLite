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
    Migration(
        version=2,
        statements=(
            # Provenance chain: asset → asset_revision → segment → embedding.
            # (Slimmed from GeoMind: no collections, entities, or relations.)
            """
            CREATE TABLE IF NOT EXISTS asset (
                id                  TEXT PRIMARY KEY,
                kind                TEXT NOT NULL,
                title               TEXT,
                source_path         TEXT,
                current_revision_id TEXT,
                deleted_at          TEXT,
                created_at          TEXT NOT NULL DEFAULT (datetime('now')),
                metadata            TEXT DEFAULT '{}',
                CHECK (kind IN ('document', 'code', 'raster', 'vector', 'table'))
            )
            """,
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_asset_source_path ON asset(source_path)",
            """
            CREATE TABLE IF NOT EXISTS asset_revision (
                id             TEXT PRIMARY KEY,
                asset_id       TEXT NOT NULL REFERENCES asset(id) ON DELETE CASCADE,
                hash           TEXT NOT NULL,
                mime_type      TEXT NOT NULL,
                size_bytes     INTEGER NOT NULL,
                parser_version TEXT NOT NULL,
                ingested_at    TEXT NOT NULL DEFAULT (datetime('now')),
                metadata       TEXT DEFAULT '{}',
                UNIQUE (asset_id, hash)
            )
            """,
            "CREATE INDEX IF NOT EXISTS idx_revision_asset ON asset_revision(asset_id)",
            "CREATE INDEX IF NOT EXISTS idx_revision_hash ON asset_revision(hash)",
            """
            CREATE TABLE IF NOT EXISTS segment (
                id           TEXT PRIMARY KEY,
                revision_id  TEXT NOT NULL REFERENCES asset_revision(id) ON DELETE CASCADE,
                segment_type TEXT NOT NULL,
                text         TEXT NOT NULL,
                locator      TEXT NOT NULL DEFAULT '{}',
                metadata     TEXT DEFAULT '{}',
                created_at   TEXT NOT NULL DEFAULT (datetime('now')),
                CHECK (segment_type IN
                    ('paragraph', 'table', 'formula', 'code_unit',
                     'heading', 'cell', 'metadata'))
            )
            """,
            "CREATE INDEX IF NOT EXISTS idx_segment_revision ON segment(revision_id)",
            # FTS5 sync — ported from GeoMind (unicode61, external content).
            """
            CREATE VIRTUAL TABLE IF NOT EXISTS segments_fts USING fts5(
                text,
                content='segment',
                content_rowid='rowid',
                tokenize='unicode61 remove_diacritics 1'
            )
            """,
            """
            CREATE TRIGGER IF NOT EXISTS segments_ai AFTER INSERT ON segment BEGIN
                INSERT INTO segments_fts(rowid, text) VALUES (new.rowid, new.text);
            END
            """,
            """
            CREATE TRIGGER IF NOT EXISTS segments_ad AFTER DELETE ON segment BEGIN
                INSERT INTO segments_fts(segments_fts, rowid, text)
                VALUES ('delete', old.rowid, old.text);
            END
            """,
            """
            CREATE TRIGGER IF NOT EXISTS segments_au AFTER UPDATE ON segment BEGIN
                INSERT INTO segments_fts(segments_fts, rowid, text)
                VALUES ('delete', old.rowid, old.text);
                INSERT INTO segments_fts(rowid, text) VALUES (new.rowid, new.text);
            END
            """,
            """
            CREATE TABLE IF NOT EXISTS embedding_record (
                segment_id  TEXT NOT NULL REFERENCES segment(id) ON DELETE CASCADE,
                space_id    TEXT NOT NULL,
                model_id    TEXT NOT NULL,
                dimension   INTEGER NOT NULL,
                checksum    TEXT NOT NULL,
                vector      BLOB NOT NULL,
                created_at  TEXT NOT NULL DEFAULT (datetime('now')),
                PRIMARY KEY (segment_id, space_id)
            )
            """,
            "CREATE INDEX IF NOT EXISTS idx_embedding_space ON embedding_record(space_id)",
            # Vector search readiness note: the sqlite-vec virtual table is
            # created at runtime (not here) because its dimension is pinned
            # to the first embedding model used — see ingest/vector_index.py.
        ),
    ),
    Migration(
        version=3,
        statements=(
            # Provenance tail: answer → citation → segment (cited-qa spec).
            """
            CREATE TABLE IF NOT EXISTS answer (
                id                TEXT PRIMARY KEY,
                question          TEXT NOT NULL,
                text              TEXT NOT NULL,
                abstained         INTEGER NOT NULL DEFAULT 0,
                abstention_reason TEXT,
                evidence          TEXT NOT NULL DEFAULT '[]',
                created_at        TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS citation (
                id           TEXT PRIMARY KEY,
                answer_id    TEXT NOT NULL REFERENCES answer(id) ON DELETE CASCADE,
                segment_id   TEXT NOT NULL REFERENCES segment(id) ON DELETE CASCADE,
                locator      TEXT NOT NULL DEFAULT '{}',
                source_rank  INTEGER NOT NULL
            )
            """,
            "CREATE INDEX IF NOT EXISTS idx_citation_answer ON citation(answer_id)",
        ),
    ),
    Migration(
        version=4,
        statements=(
            # ROI registry + acquired scene registry (scene-acquisition spec)
            """
            CREATE TABLE IF NOT EXISTS roi (
                id         TEXT PRIMARY KEY,
                name       TEXT NOT NULL,
                geometry   TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS scene (
                id          TEXT PRIMARY KEY,
                roi_id      TEXT REFERENCES roi(id) ON DELETE SET NULL,
                sensor      TEXT NOT NULL,
                scene_id    TEXT NOT NULL,
                scene_date  TEXT,
                cloud_cover REAL,
                directory   TEXT NOT NULL,
                digest      TEXT NOT NULL,
                asset_id    TEXT,
                revision_id TEXT,
                metadata    TEXT NOT NULL DEFAULT '{}',
                created_at  TEXT NOT NULL DEFAULT (datetime('now')),
                UNIQUE (roi_id, scene_id)
            )
            """,
            "CREATE INDEX IF NOT EXISTS idx_scene_roi ON scene(roi_id)",
        ),
    ),
    Migration(
        version=5,
        statements=(
            # Agent chat history (agent-chat spec)
            """
            CREATE TABLE IF NOT EXISTS conversation (
                id         TEXT PRIMARY KEY,
                title      TEXT,
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS turn (
                id              TEXT PRIMARY KEY,
                conversation_id TEXT NOT NULL REFERENCES conversation(id) ON DELETE CASCADE,
                role            TEXT NOT NULL,
                content         TEXT NOT NULL DEFAULT '',
                tool_calls      TEXT NOT NULL DEFAULT '[]',
                created_at      TEXT NOT NULL DEFAULT (datetime('now')),
                CHECK (role IN ('user', 'assistant', 'tool'))
            )
            """,
            "CREATE INDEX IF NOT EXISTS idx_turn_conversation ON turn(conversation_id, created_at)",
        ),
    ),
    Migration(
        version=6,
        statements=(
            """
            CREATE TABLE IF NOT EXISTS layer (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                kind TEXT NOT NULL CHECK (kind IN ('raster', 'vector')),
                source_path TEXT NOT NULL,
                scene_row_id TEXT REFERENCES scene(id) ON DELETE CASCADE,
                band TEXT,
                acquired_at TEXT,
                sensor TEXT,
                digest TEXT NOT NULL,
                crs TEXT,
                width INTEGER,
                height INTEGER,
                dtype TEXT,
                nodata REAL,
                metadata TEXT NOT NULL DEFAULT '{}',
                style TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL DEFAULT (datetime('now')),
                CHECK (kind = 'vector' OR band IS NOT NULL),
                UNIQUE (scene_row_id, source_path)
            )
            """,
            "CREATE INDEX IF NOT EXISTS idx_layer_scene ON layer(scene_row_id)",
            "CREATE INDEX IF NOT EXISTS idx_layer_date ON layer(acquired_at)",
            "CREATE INDEX IF NOT EXISTS idx_layer_band ON layer(band)",
            """
            CREATE TABLE IF NOT EXISTS analysis_run (
                id TEXT PRIMARY KEY,
                kind TEXT NOT NULL,
                parameters TEXT NOT NULL,
                result TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS user_skill (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                description TEXT NOT NULL,
                version INTEGER NOT NULL,
                definition TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'active'
                    CHECK (status IN ('active', 'disabled')),
                created_at TEXT NOT NULL DEFAULT (datetime('now')),
                updated_at TEXT NOT NULL DEFAULT (datetime('now')),
                UNIQUE (name, version)
            )
            """,
            "CREATE INDEX IF NOT EXISTS idx_user_skill_name ON user_skill(name, version DESC)",
            """
            CREATE TABLE IF NOT EXISTS skill_run (
                id TEXT PRIMARY KEY,
                skill_id TEXT NOT NULL REFERENCES user_skill(id),
                skill_version INTEGER NOT NULL,
                status TEXT NOT NULL,
                inputs TEXT NOT NULL DEFAULT '{}',
                result TEXT NOT NULL DEFAULT '{}',
                error_code TEXT,
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """,
            "CREATE INDEX IF NOT EXISTS idx_skill_run_skill "
            "ON skill_run(skill_id, created_at DESC)",
        ),
    ),
    Migration(
        version=7,
        statements=(
            """
            CREATE TABLE IF NOT EXISTS background_job (
                job_id TEXT PRIMARY KEY,
                kind TEXT NOT NULL,
                status TEXT NOT NULL CHECK (
                    status IN ('pending','running','succeeded','failed','cancelled')
                ),
                progress REAL NOT NULL DEFAULT 0,
                stage TEXT,
                result TEXT,
                error_code TEXT,
                correlation_id TEXT NOT NULL,
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL
            )
            """,
            "CREATE INDEX IF NOT EXISTS idx_background_job_created "
            "ON background_job(created_at DESC)",
            "CREATE INDEX IF NOT EXISTS idx_background_job_status "
            "ON background_job(status, updated_at DESC)",
        ),
    ),
    Migration(
        version=8,
        statements=(
            """
            CREATE TABLE IF NOT EXISTS agent_run (
                run_id TEXT PRIMARY KEY,
                conversation_id TEXT NOT NULL REFERENCES conversation(id) ON DELETE CASCADE,
                status TEXT NOT NULL CHECK (
                    status IN ('pending','running','completed','failed','cancelled','interrupted')
                ),
                error_code TEXT,
                last_sequence INTEGER NOT NULL DEFAULT 0,
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL
            )
            """,
            "CREATE INDEX IF NOT EXISTS idx_agent_run_conversation "
            "ON agent_run(conversation_id, created_at DESC)",
            "CREATE INDEX IF NOT EXISTS idx_agent_run_status "
            "ON agent_run(status, updated_at DESC)",
            """
            CREATE TABLE IF NOT EXISTS agent_run_event (
                run_id TEXT NOT NULL REFERENCES agent_run(run_id) ON DELETE CASCADE,
                sequence INTEGER NOT NULL,
                event_type TEXT NOT NULL,
                payload TEXT NOT NULL,
                created_at REAL NOT NULL,
                PRIMARY KEY (run_id, sequence)
            )
            """,
            "CREATE INDEX IF NOT EXISTS idx_agent_run_event_created "
            "ON agent_run_event(run_id, created_at)",
        ),
    ),
    Migration(
        version=9,
        statements=(
            """
            CREATE TABLE IF NOT EXISTS memory_item (
                id TEXT PRIMARY KEY,
                category TEXT NOT NULL,
                content TEXT NOT NULL,
                status TEXT NOT NULL CHECK (status IN ('active','disabled')),
                source_run_id TEXT REFERENCES agent_run(run_id) ON DELETE SET NULL,
                source_conversation_id TEXT REFERENCES conversation(id) ON DELETE SET NULL,
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL
            )
            """,
            "CREATE INDEX IF NOT EXISTS idx_memory_item_status "
            "ON memory_item(status, updated_at DESC)",
            """
            CREATE TABLE IF NOT EXISTS memory_proposal (
                id TEXT PRIMARY KEY,
                category TEXT NOT NULL,
                content TEXT NOT NULL,
                rationale TEXT NOT NULL,
                status TEXT NOT NULL CHECK (status IN ('pending','approved','rejected')),
                source_run_id TEXT REFERENCES agent_run(run_id) ON DELETE SET NULL,
                source_conversation_id TEXT REFERENCES conversation(id) ON DELETE SET NULL,
                memory_id TEXT REFERENCES memory_item(id) ON DELETE SET NULL,
                created_at REAL NOT NULL,
                resolved_at REAL
            )
            """,
            "CREATE INDEX IF NOT EXISTS idx_memory_proposal_status "
            "ON memory_proposal(status, created_at DESC)",
        ),
    ),
    Migration(
        version=10,
        statements=(
            "ALTER TABLE background_job ADD COLUMN parent_run_id TEXT "
            "REFERENCES agent_run(run_id) ON DELETE SET NULL",
            "CREATE INDEX IF NOT EXISTS idx_background_job_parent_run "
            "ON background_job(parent_run_id, status)",
        ),
    ),
    Migration(
        version=11,
        statements=(
            """
            CREATE TABLE IF NOT EXISTS agent_approval (
                id TEXT PRIMARY KEY,
                run_id TEXT NOT NULL REFERENCES agent_run(run_id) ON DELETE CASCADE,
                tool_name TEXT NOT NULL,
                summary TEXT NOT NULL,
                status TEXT NOT NULL CHECK (status IN ('pending','approved','rejected','expired')),
                created_at REAL NOT NULL,
                resolved_at REAL
            )
            """,
            "CREATE INDEX IF NOT EXISTS idx_agent_approval_run_status "
            "ON agent_approval(run_id, status, created_at)",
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
