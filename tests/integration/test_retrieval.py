"""Hybrid retrieval: fusion, relevance, deleted exclusion, provenance."""

from __future__ import annotations

import pytest

from geomindlite.embeddings import HashingProvider
from geomindlite.ingest.pipeline import ingest_file
from geomindlite.ingest.store import soft_delete_asset
from geomindlite.retrieval import hybrid_search
from geomindlite.retrieval.fusion import rrf_fuse
from geomindlite.workspace import create_workspace

pytestmark = pytest.mark.asyncio


@pytest.fixture
def corpus(tmp_path):
    workspace = create_workspace(tmp_path / "ws")
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "agronomy.md").write_text(
        "# Agronomy\n\nSugarcane nitrogen deficiency shows as yellow "
        "midrib chlorosis in mature leaves.\n\n## Irrigation\n\nDrip "
        "irrigation reduced water use by thirty percent."
    )
    (docs / "remote_sensing.md").write_text(
        "# Remote Sensing\n\nNDVI values above 0.6 indicate healthy "
        "vegetation cover in the parcel.\n\nSentinel-2 revisits every five "
        "days with thirteen bands."
    )
    for doc in sorted(docs.glob("*.md")):
        ingest_file(workspace, doc, HashingProvider())
    return workspace


def _search(workspace, query, **kw):
    return hybrid_search(
        workspace, query, embedder=HashingProvider(), **kw
    )


def test_rrf_fusion_math() -> None:
    from geomindlite.retrieval.fusion import SearchHit

    a = [SearchHit(segment_id="x", text=""), SearchHit(segment_id="y", text="")]
    b = [SearchHit(segment_id="y", text=""), SearchHit(segment_id="x", text="")]
    fused = rrf_fuse([a, b], top_n=2)
    assert fused[0].segment_id == "x" and fused[1].segment_id == "y"
    # x: 1/61 + 1/62 > y: 1/61 + 1/62? — equal ranks swapped: y first in b
    # x is rank0 in a, rank1 in b → same for y → tie broken by insertion
    assert fused[0].score >= fused[1].score


def test_lexical_match_found(corpus) -> None:
    hits = _search(corpus, "chlorosis midrib yellow")
    assert hits, "expected lexical match"
    assert any("chlorosis" in h.text for h in hits)


def test_semantic_match_found(corpus) -> None:
    hits = _search(corpus, "healthy vegetation index canopy greenness")
    assert hits, "expected dense-channel contribution"
    assert any("NDVI" in h.text for h in hits)


def test_relevance_scale_and_provenance(corpus) -> None:
    hits = _search(corpus, "drip irrigation water usage")
    assert hits
    for hit in hits:
        assert 0.0 <= hit.relevance <= 1.0
        provenance = hit.provenance()
        assert provenance["segment_id"]
        assert provenance["revision_id"]
        assert provenance["digest"]
        assert provenance["title"]


def test_deleted_assets_excluded(corpus, tmp_path) -> None:
    hits = _search(corpus, "chlorosis")
    assert hits
    victim = hits[0]
    corpus.db.write(
        lambda conn: soft_delete_asset(conn, victim.asset_id)
    )
    after = _search(corpus, "chlorosis")
    assert all(h.asset_id != victim.asset_id for h in after)


def test_current_revision_only(corpus, tmp_path) -> None:
    # supersede a document's content; the old revision must vanish
    doc = tmp_path / "docs" / "agronomy.md"
    doc.write_text("# Agronomy\n\nCompletely new text about hail events.")
    ingest_file(corpus, doc, HashingProvider())
    hits = _search(corpus, "chlorosis midrib")
    # dense KNN may still return the surviving (new) segment as a neighbor,
    # but no superseded text may appear
    assert all("chlorosis" not in h.text for h in hits), (
        "superseded revision must not be retrievable"
    )


def test_degraded_sparse_only(corpus) -> None:
    # no embedder → sparse-only path
    hits = hybrid_search(corpus, "chlorosis")
    assert hits


async def test_search_route(app, client, tmp_path):
    from geomindlite.ingest.pipeline import ingest_file
    from geomindlite.workspace import create_workspace

    workspace = create_workspace(tmp_path / "ws")
    workspace.settings.embedding_provider = "hashing"  # keep tests offline
    doc = tmp_path / "d.md"
    doc.write_text("# Note\n\nThe reservoir level is at seventy percent.")
    ingest_file(workspace, doc, HashingProvider())
    app.state.core.workspace = workspace

    resp = await client.post(
        "/api/v1/search", json={"query": "reservoir level"}
    )
    assert resp.status_code == 200
    hits = resp.json()["hits"]
    assert hits
    assert 0 <= hits[0]["relevance"] <= 1

    # dense KNN always returns nearest neighbors — a tiny corpus still
    # yields the lone segment, but at zero relevance
    empty = await client.post("/api/v1/search", json={"query": "zzz"})
    assert empty.status_code == 200
    for hit in empty.json()["hits"]:
        assert hit["relevance"] < 0.2
