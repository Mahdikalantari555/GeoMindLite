"""Embeddings: hashing determinism, factory fallback, checksum reuse."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from geomindlite.config import WorkspaceSettings
from geomindlite.embeddings import HashingProvider, build_embedder, checksum
from geomindlite.errors import GeoLiteError
from geomindlite.ingest.vector_index import ensure_vector_table


def test_hashing_deterministic_across_instances() -> None:
    a = HashingProvider().embed(["sugarcane nitrogen stress"])
    b = HashingProvider().embed(["sugarcane nitrogen stress"])
    assert np.array_equal(a, b)
    assert a.shape == (1, 384)
    assert abs(float(np.linalg.norm(a[0])) - 1.0) < 1e-5


def test_hashing_distinguishes_texts() -> None:
    a = HashingProvider().embed(["irrigation schedule"])[0]
    b = HashingProvider().embed(["cloud mask bits"])[0]
    assert float(np.dot(a, b)) < 0.99


def test_factory_hashing_selected() -> None:
    settings = WorkspaceSettings(embedding_provider="hashing")
    embedder = build_embedder(settings)
    assert isinstance(embedder, HashingProvider)


def test_factory_offline_without_cache_falls_back(monkeypatch) -> None:
    monkeypatch.setattr(
        "geomindlite.embeddings.factory._model_cached", lambda _m: False
    )
    settings = WorkspaceSettings(offline=True)  # onnx default, nothing cached
    embedder = build_embedder(settings)
    assert isinstance(embedder, HashingProvider)


def test_checksum_stable() -> None:
    assert checksum("same text") == checksum("same text")
    assert checksum("same text") != checksum("other text")


def test_vector_table_dimension_pin(tmp_path: Path) -> None:
    import sqlite3

    from geomindlite.storage.database import _load_sqlite_vec

    conn = sqlite3.connect(tmp_path / "t.sqlite3")
    conn.isolation_level = None
    if not _load_sqlite_vec(conn):
        pytest.skip("sqlite-vec unavailable on this build")
    conn.execute("CREATE TABLE geomindlite_meta (key TEXT PRIMARY KEY, value TEXT)")
    ensure_vector_table(conn, 384)
    ensure_vector_table(conn, 384)  # idempotent
    with pytest.raises(GeoLiteError) as exc_info:
        ensure_vector_table(conn, 768)
    assert exc_info.value.code == "embedding_space_mismatch"
