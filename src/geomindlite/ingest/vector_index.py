"""sqlite-vec vector index bootstrap and KNN access.

The `vec_segments` virtual table is created at runtime because its
dimension is pinned to the first embedding space used
(text-embeddings spec: "space mismatch fails loudly"). rowid matches
embedding_record.rowid; space filtering happens in SQL joins.
"""

from __future__ import annotations

import sqlite3
from typing import Any

from geomindlite.errors import GeoLiteError


def vector_table_ready(conn: sqlite3.Connection) -> bool:
    row = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='vec_segments'"
    ).fetchone()
    return row is not None


def ensure_vector_table(conn: sqlite3.Connection, dimension: int) -> None:
    """Create `vec_segments` pinned to `dimension` on first use.

    Requires the sqlite-vec extension to be loaded on this connection
    (Database connections attempt it at open time).
    """
    if vector_table_ready(conn):
        # Pin check: mismatched dimension against an existing table fails
        # loudly instead of mixing spaces (embedding_record guards space).
        row = conn.execute(
            "SELECT value FROM geomindlite_meta WHERE key='vec_dimension'"
        ).fetchone()
        if row is not None and int(row[0]) != dimension:
            raise GeoLiteError(
                "embedding_space_mismatch",
                f"Vector index pinned to dim {row[0]}; requested {dimension}. "
                "Reindex (delete workspace embeddings and re-ingest) required.",
                http_status=409,
            )
        return
    conn.execute(
        f"CREATE VIRTUAL TABLE vec_segments USING vec0(embedding float[{dimension}])"
    )
    conn.execute(
        "INSERT INTO geomindlite_meta (key, value) VALUES ('vec_dimension', ?)"
        " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (str(dimension),),
    )


def insert_vector(
    conn: sqlite3.Connection, rowid: int, vector: list[float] | Any
) -> None:
    """Insert one vec row under an explicit rowid (matching
    embedding_record.rowid, so KNN joins stay exact). sqlite-vec accepts
    compact float32 blobs."""
    import numpy as np

    blob = np.asarray(vector, dtype=np.float32).tobytes()
    conn.execute(
        "INSERT INTO vec_segments(rowid, embedding) VALUES (?, ?)",
        (rowid, blob),
    )


def knn_search(
    conn: sqlite3.Connection,
    query_vector: list[float] | Any,
    k: int,
    space_id: str,
) -> list[dict[str, Any]]:
    """K nearest segments within one space: vec KNN → join → space filter.

    sqlite-vec has no per-row metadata filter, so we over-fetch and filter
    by space in the join (v1 hosts a single text space in practice).
    """
    import numpy as np

    blob = np.asarray(query_vector, dtype=np.float32).tobytes()
    fetch_k = min(k * 4, 256)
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
    hits: list[dict[str, Any]] = []
    for row in rows:
        if row["space_id"] != space_id:
            continue
        hits.append(
            {"segment_id": row["segment_id"], "distance": float(row["distance"])}
        )
        if len(hits) >= k:
            break
    return hits
