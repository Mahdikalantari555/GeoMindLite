"""Hybrid search over the workspace: FTS5 sparse + sqlite-vec dense, fused.

Runs entirely on one read connection (workspace-storage discipline); live
content only — soft-deleted assets and non-current revisions excluded
(GeoMind audit M-051).
"""

from __future__ import annotations

import sqlite3
from typing import Any

from geomindlite.embeddings.protocol import EmbedderProtocol
from geomindlite.retrieval.fusion import SearchHit, rrf_fuse
from geomindlite.workspace import Workspace

_PROVENANCE_JOIN = """
FROM segment s
JOIN asset_revision r ON r.id = s.revision_id
JOIN asset a ON a.id = r.asset_id
    AND a.deleted_at IS NULL
    AND a.current_revision_id = s.revision_id
"""


def _hit_from_row(row: sqlite3.Row) -> SearchHit:
    return SearchHit(
        segment_id=row["segment_id"],
        text=row["text"],
        locator=json_load(row["locator"]),
        segment_type=row["segment_type"],
        asset_id=row["asset_id"],
        revision_id=row["revision_id"],
        asset_title=row["asset_title"],
        source_path=row["source_path"],
        digest=row["digest"],
    )


def json_load(raw: str) -> dict[str, Any]:
    import json

    return json.loads(raw) if raw else {}


def sparse_search(
    conn: sqlite3.Connection, query: str, k: int
) -> list[SearchHit]:
    """FTS5 bm25-ranked hits, sparse score = |bm25| mapped by s/(1+s)."""
    sql = f"""
        SELECT s.id AS segment_id, s.text, s.locator, s.segment_type,
               r.id AS revision_id, r.hash AS digest,
               a.id AS asset_id, a.title AS asset_title, a.source_path,
               bm25(segments_fts) AS bm25_value
        {_PROVENANCE_JOIN}
        JOIN segments_fts ON segments_fts.rowid = s.rowid
        WHERE segments_fts MATCH ?
        ORDER BY bm25_value
        LIMIT ?
    """
    try:
        rows = conn.execute(sql, (query, k)).fetchall()
    except sqlite3.OperationalError:
        return []  # malformed FTS query text (e.g. bare quotes)
    hits: list[SearchHit] = []
    for row in rows:
        hit = _hit_from_row(row)
        magnitude = abs(float(row["bm25_value"]))
        hit.sparse_score = magnitude / (1.0 + magnitude) if magnitude > 0 else 0.0
        hits.append(hit)
    return hits


def dense_search(
    conn: sqlite3.Connection,
    embedder: EmbedderProtocol,
    query: str,
    k: int,
) -> list[SearchHit]:
    """vec KNN → space filter → cosine derived from L2 on unit vectors."""
    query_vector = embedder.embed([query])[0]
    blob = query_vector.astype("float32").tobytes()
    fetch_k = min(k * 4, 256)
    try:
        rows = conn.execute(
            """
            SELECT er.segment_id, er.space_id, vec.distance
            FROM vec_segments vec
            JOIN embedding_record er ON er.rowid = vec.rowid
            WHERE vec.embedding MATCH ? AND vec.k = ?
            ORDER BY vec.distance
            """,
            (blob, fetch_k),
        ).fetchall()
    except sqlite3.OperationalError:
        return []  # no vec table (degraded) or extension missing
    segment_ids = []
    distances: dict[str, float] = {}
    for row in rows:
        if row["space_id"] != embedder.space_id:
            continue
        segment_ids.append(row["segment_id"])
        distances[row["segment_id"]] = float(row["distance"])
        if len(segment_ids) >= k:
            break
    if not segment_ids:
        return []
    placeholders = ",".join("?" * len(segment_ids))
    rows = conn.execute(
        f"""
        SELECT s.id AS segment_id, s.text, s.locator, s.segment_type,
               r.id AS revision_id, r.hash AS digest,
               a.id AS asset_id, a.title AS asset_title, a.source_path
        {_PROVENANCE_JOIN}
        WHERE s.id IN ({placeholders})
        """,
        segment_ids,
    ).fetchall()
    hits: list[SearchHit] = []
    for row in rows:
        hit = _hit_from_row(row)
        distance = distances.get(hit.segment_id)
        if distance is not None:
            # L2 on unit vectors: d² = 2 - 2cos → cos = 1 - d²/2
            cosine = 1.0 - (distance * distance) / 2.0
            hit.dense_score = min(1.0, max(0.0, cosine))
        hits.append(hit)
    hits.sort(key=lambda h: h.dense_score or 0.0, reverse=True)
    return hits


def hybrid_search(
    workspace: Workspace,
    query: str,
    *,
    k: int = 8,
    embedder: EmbedderProtocol | None = None,
) -> list[SearchHit]:
    """Fuse sparse + dense channels (dense skipped when no embedder/vec)."""

    def search(conn: sqlite3.Connection) -> list[SearchHit]:
        sparse = sparse_search(conn, query, k)
        dense: list[SearchHit] = []
        if embedder is not None:
            dense = dense_search(conn, embedder, query, k)
        return rrf_fuse([sparse, dense], top_n=k)

    return workspace.db.read(search)
