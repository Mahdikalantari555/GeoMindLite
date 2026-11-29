"""Asset queries and soft delete (document-ingest spec: inspection API)."""

from __future__ import annotations

import sqlite3
from typing import Any

from geomindlite.errors import GeoLiteError

_LIST_SQL = """
SELECT a.id, a.kind, a.title, a.source_path, a.deleted_at, a.created_at,
       r.id AS revision_id, r.hash AS digest, r.ingested_at,
       (SELECT COUNT(*) FROM segment s WHERE s.revision_id = r.id) AS segments
FROM asset a
LEFT JOIN asset_revision r ON r.id = a.current_revision_id
WHERE (:include_deleted = 1 OR a.deleted_at IS NULL)
ORDER BY a.created_at DESC, a.id DESC
LIMIT :limit OFFSET :offset
"""


def list_assets(
    conn: sqlite3.Connection,
    *,
    include_deleted: bool = False,
    limit: int = 100,
    offset: int = 0,
) -> list[dict[str, Any]]:
    rows = conn.execute(
        _LIST_SQL,
        {
            "include_deleted": 1 if include_deleted else 0,
            "limit": limit,
            "offset": offset,
        },
    ).fetchall()
    return [_row_to_dict(row) for row in rows]


def get_asset(conn: sqlite3.Connection, asset_id: str) -> dict[str, Any] | None:
    row = conn.execute(
        """
        SELECT a.id, a.kind, a.title, a.source_path, a.deleted_at, a.created_at,
               r.id AS revision_id, r.hash AS digest, r.ingested_at,
               (SELECT COUNT(*) FROM segment s WHERE s.revision_id = r.id) AS segments
        FROM asset a
        LEFT JOIN asset_revision r ON r.id = a.current_revision_id
        WHERE a.id = ?
        """,
        (asset_id,),
    ).fetchone()
    if row is None:
        return None
    detail = _row_to_dict(row)
    detail["revisions"] = [
        {
            "id": r["id"],
            "hash": r["hash"],
            "mime_type": r["mime_type"],
            "size_bytes": r["size_bytes"],
            "parser_version": r["parser_version"],
            "ingested_at": r["ingested_at"],
            "segments": r["segment_count"],
        }
        for r in conn.execute(
            """
            SELECT r.*, (SELECT COUNT(*) FROM segment s
                         WHERE s.revision_id = r.id) AS segment_count
            FROM asset_revision r WHERE r.asset_id = ?
            ORDER BY r.ingested_at DESC
            """,
            (asset_id,),
        ).fetchall()
    ]
    return detail


def soft_delete_asset(conn: sqlite3.Connection, asset_id: str) -> None:
    row = conn.execute(
        "SELECT id FROM asset WHERE id = ? AND deleted_at IS NULL", (asset_id,)
    ).fetchone()
    if row is None:
        raise GeoLiteError(
            "asset_not_found",
            f"No live asset {asset_id}.",
            http_status=404,
        )
    conn.execute(
        "UPDATE asset SET deleted_at = datetime('now') WHERE id = ?", (asset_id,)
    )


def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "kind": row["kind"],
        "title": row["title"],
        "source_path": row["source_path"],
        "deleted": row["deleted_at"] is not None,
        "created_at": row["created_at"],
        "revision_id": row["revision_id"],
        "digest": row["digest"],
        "ingested_at": row["ingested_at"],
        "segments": row["segments"],
    }
