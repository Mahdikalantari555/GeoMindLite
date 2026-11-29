"""Reciprocal Rank Fusion + relevance components.

Ported from GeoMind's fusion.py including the M-059 fix: fused rank values
are tiny constant-scale numbers (~1/61), NOT relevance — thresholds must
compare against the documented [0,1] relevance components instead.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

_RRF_K = 60
_RRF_TOP_SCORE = 1.0 / (_RRF_K + 1.0)
_RRF_SCORE_CEILING = 0.05


@dataclass
class SearchHit:
    segment_id: str
    text: str
    locator: dict[str, Any] = field(default_factory=dict)
    segment_type: str = "paragraph"
    asset_id: str | None = None
    revision_id: str | None = None
    asset_title: str | None = None
    source_path: str | None = None
    digest: str | None = None
    score: float = 0.0  # fused RRF value (rank-scale)
    dense_score: float | None = None  # cosine similarity ∈ [0,1]
    sparse_score: float | None = None  # bm25 mapped s/(1+s) ∈ (0,1)
    rank: int = 0

    @property
    def relevance(self) -> float:
        """Documented [0,1] relevance for threshold decisions (M-059)."""
        if self.dense_score is not None:
            return min(1.0, max(0.0, self.dense_score))
        if self.sparse_score is not None:
            return min(1.0, max(0.0, self.sparse_score))
        # bare fused value → rescale by single-list max
        if self.score <= _RRF_SCORE_CEILING:
            return min(1.0, max(0.0, self.score / _RRF_TOP_SCORE))
        return min(1.0, max(0.0, self.score))

    def provenance(self) -> dict[str, Any]:
        return {
            "segment_id": self.segment_id,
            "revision_id": self.revision_id,
            "digest": self.digest,
            "asset_id": self.asset_id,
            "title": self.asset_title,
            "source_path": self.source_path,
            "segment_type": self.segment_type,
            "locator": self.locator,
        }


def rrf_fuse(
    groups: list[list[SearchHit]],
    *,
    top_n: int,
    k: int = _RRF_K,
) -> list[SearchHit]:
    """Fuse ranked lists: score = Σ 1/(k + rank + 1) across lists."""
    scores: dict[str, float] = {}
    by_id: dict[str, SearchHit] = {}
    seen: dict[str, set[int]] = {}
    for group_idx, group in enumerate(groups):
        for rank, hit in enumerate(group):
            key = hit.segment_id
            if key not in by_id:
                by_id[key] = hit
                seen[key] = set()
            else:
                if by_id[key].dense_score is None and hit.dense_score is not None:
                    by_id[key].dense_score = hit.dense_score
                if by_id[key].sparse_score is None and hit.sparse_score is not None:
                    by_id[key].sparse_score = hit.sparse_score
            if group_idx not in seen[key]:
                seen[key].add(group_idx)
                scores[key] = scores.get(key, 0.0) + 1.0 / (k + rank + 1)
    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)[:top_n]
    for position, (key, score) in enumerate(ranked):
        by_id[key].score = score
        by_id[key].rank = position
    return [by_id[key] for key, _ in ranked]
