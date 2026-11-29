"""Ingest pipeline: hash → object → asset/revision → parse → chunk →
embed → persist, idempotent per (asset path, content hash).

Runs entirely on sync storage; the gateway wraps calls in to_thread.
A single write transaction covers revision + segments + embeddings + vec
rows, so FTS triggers and vector inserts commit atomically together.
"""

from __future__ import annotations

import hashlib
import json
import logging
import mimetypes
import sqlite3
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from geomindlite.embeddings.factory import checksum
from geomindlite.embeddings.protocol import EmbedderProtocol
from geomindlite.errors import GeoLiteError
from geomindlite.ingest.loaders import CODE_EXTENSIONS, PARSER_VERSION, load_segments
from geomindlite.ingest.vector_index import ensure_vector_table, insert_vector
from geomindlite.workspace import Workspace

log = logging.getLogger("geomindlite.ingest")

ProgressFn = Callable[[float, str | None], None]


@dataclass
class IngestResult:
    asset_id: str
    revision_id: str
    digest: str
    segments: int
    reused: bool  # True when an identical revision already existed


def ingest_file(
    workspace: Workspace,
    path: Path,
    embedder: EmbedderProtocol,
    on_progress: ProgressFn | None = None,
) -> IngestResult:
    """Ingest one file into the workspace (document-ingest spec)."""
    path = Path(path).expanduser().resolve()
    if not path.is_file():
        raise GeoLiteError("parse_failed", f"{path}: no such file", http_status=400)

    def progress(value: float, stage: str | None = None) -> None:
        if on_progress:
            on_progress(value, stage)

    progress(0.05, "hashing")
    data = path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"

    workspace.objects.put_bytes(data)  # write-once, dedupes by digest

    source_path = str(path)
    current = _find_current_revision(workspace, source_path, digest)
    if current is not None:
        asset_id, revision_id, segment_count = current
        progress(1.0, "done")
        return IngestResult(
            asset_id=asset_id,
            revision_id=revision_id,
            digest=digest,
            segments=segment_count,
            reused=True,
        )

    progress(0.2, "parsing")
    drafts, _ = load_segments(path)

    progress(0.4, "embedding")
    vectors = embedder.embed([draft.text for draft in drafts])
    if vectors.shape[0] != len(drafts):
        raise GeoLiteError(
            "embedding_failed",
            "Embedder returned mismatched batch size.",
            http_status=500,
        )

    progress(0.8, "persisting")
    kind = _asset_kind(path)

    def persist(conn: sqlite3.Connection) -> IngestResult:
        ensure_vector_table(conn, embedder.dimension)

        asset_id = _find_or_create_asset(conn, source_path, kind, path.stem)
        revision_id = uuid.uuid4().hex[:16]

        # Same asset + same hash already registered (but not current)?
        existing = conn.execute(
            "SELECT id FROM asset_revision WHERE asset_id = ? AND hash = ?",
            (asset_id, digest),
        ).fetchone()
        if existing is not None:
            conn.execute(
                "UPDATE asset SET current_revision_id = ?, deleted_at = NULL"
                " WHERE id = ?",
                (existing["id"], asset_id),
            )
            count = conn.execute(
                "SELECT COUNT(*) AS n FROM segment WHERE revision_id = ?",
                (existing["id"],),
            ).fetchone()["n"]
            return IngestResult(
                asset_id, existing["id"], digest, int(count), reused=True
            )

        conn.execute(
            "INSERT INTO asset_revision"
            " (id, asset_id, hash, mime_type, size_bytes, parser_version)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (revision_id, asset_id, digest, mime, len(data), PARSER_VERSION),
        )
        for order, draft in enumerate(drafts):
            segment_id = uuid.uuid4().hex[:16]
            conn.execute(
                "INSERT INTO segment (id, revision_id, segment_type, text, locator, metadata)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (
                    segment_id,
                    revision_id,
                    draft.segment_type,
                    draft.text,
                    json.dumps(draft.locator, ensure_ascii=False),
                    json.dumps(draft.metadata, ensure_ascii=False),
                ),
            )
            cursor = conn.execute(
                "INSERT INTO embedding_record"
                " (segment_id, space_id, model_id, dimension, checksum, vector)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (
                    segment_id,
                    embedder.space_id,
                    embedder.model_id,
                    int(embedder.dimension),
                    checksum(draft.text),
                    np.asarray(vectors[order], dtype=np.float32).tobytes(),
                ),
            )
            # vec row carries the embedding_record rowid → exact KNN join
            insert_vector(
                conn, int(cursor.lastrowid), vectors[order].tolist()
            )
        conn.execute(
            "UPDATE asset SET current_revision_id = ? WHERE id = ?",
            (revision_id, asset_id),
        )
        return IngestResult(asset_id, revision_id, digest, len(drafts), reused=False)

    result = workspace.db.write(persist)
    progress(1.0, "done")
    return result


def _find_or_create_asset(
    conn: sqlite3.Connection, source_path: str, kind: str, title: str
) -> str:
    row = conn.execute(
        "SELECT id FROM asset WHERE source_path = ?", (source_path,)
    ).fetchone()
    if row is not None:
        return str(row["id"])
    asset_id = uuid.uuid4().hex[:16]
    conn.execute(
        "INSERT INTO asset (id, kind, title, source_path, metadata)"
        " VALUES (?, ?, ?, ?, '{}')",
        (asset_id, kind, title, source_path),
    )
    return asset_id


def _find_current_revision(
    workspace: Workspace, source_path: str, digest: str
) -> tuple[str, str, int] | None:
    """Existing live revision for (path, digest)? → (asset, revision, segs)."""

    def lookup(conn: sqlite3.Connection) -> tuple[str, str, int] | None:
        row = conn.execute(
            """
            SELECT a.id AS asset_id, r.id AS revision_id
            FROM asset a
            JOIN asset_revision r ON r.id = a.current_revision_id
            WHERE a.source_path = ? AND r.hash = ? AND a.deleted_at IS NULL
            """,
            (source_path, digest),
        ).fetchone()
        if row is None:
            return None
        count = conn.execute(
            "SELECT COUNT(*) AS n FROM segment WHERE revision_id = ?",
            (row["revision_id"],),
        ).fetchone()["n"]
        return (row["asset_id"], row["revision_id"], int(count))

    return workspace.db.read(lookup)


def _asset_kind(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix in {".tif", ".tiff"}:
        return "raster"
    if suffix in {".geojson", ".shp"}:
        return "vector"
    if suffix == ".csv":
        return "table"
    if suffix in CODE_EXTENSIONS:
        return "code"
    return "document"
