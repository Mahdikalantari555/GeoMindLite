"""Retrieval: hybrid search (FTS5 + sqlite-vec, RRF fusion)."""

from __future__ import annotations

from geomindlite.retrieval.fusion import rrf_fuse
from geomindlite.retrieval.search import SearchHit, hybrid_search

__all__ = ["SearchHit", "hybrid_search", "rrf_fuse"]
