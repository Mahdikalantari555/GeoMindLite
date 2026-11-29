"""Answer inspection (cited-qa spec: GET answer with resolvable citations)."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from geomindlite.errors import GeoLiteError


def get_answer(conn: sqlite3.Connection, answer_id: str) -> dict[str, Any]:
    row = conn.execute(
        "SELECT id, question, text, abstained, abstention_reason, evidence, created_at"
        " FROM answer WHERE id = ?",
        (answer_id,),
    ).fetchone()
    if row is None:
        raise GeoLiteError(
            "answer_not_found", f"No answer {answer_id}.", http_status=404
        )
    citations = [
        {
            "segment_id": c["segment_id"],
            "locator": json.loads(c["locator"]),
            "source_rank": c["source_rank"],
            "resolves": c["segment_id"] is not None,
        }
        for c in conn.execute(
            """
            SELECT ci.segment_id, ci.locator, ci.source_rank
            FROM citation ci
            JOIN segment s ON s.id = ci.segment_id
            WHERE ci.answer_id = ?
            ORDER BY ci.source_rank
            """,
            (answer_id,),
        ).fetchall()
    ]
    return {
        "id": row["id"],
        "question": row["question"],
        "text": row["text"],
        "abstained": bool(row["abstained"]),
        "abstention_reason": row["abstention_reason"],
        "evidence": json.loads(row["evidence"] or "[]"),
        "created_at": row["created_at"],
        "citations": citations,
    }
