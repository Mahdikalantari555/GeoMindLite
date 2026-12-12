"""Ingest pipeline + routes: idempotence, revisions, soft delete, jobs."""

from __future__ import annotations

import asyncio

import pytest

from geomindlite.embeddings import HashingProvider
from geomindlite.ingest.pipeline import ingest_file
from geomindlite.ingest.store import get_asset, soft_delete_asset
from geomindlite.workspace import create_workspace


@pytest.fixture
def workspace(tmp_path):
    return create_workspace(tmp_path / "ws")

@pytest.fixture
def sample_md(tmp_path):
    doc = tmp_path / "docs" / "report.md"
    doc.parent.mkdir(parents=True)
    doc.write_text(
        "# Report\n\nThe NDVI of parcel A stayed above 0.6 this season.\n\n"
        "## Notes\n\nIrrigation reduced water usage by 20 percent."
    )
    return doc


def _ingest(workspace, path, embedder=None):
    return ingest_file(workspace, path, embedder or HashingProvider())


def test_first_ingest_then_idempotent_reingest(workspace, sample_md) -> None:
    first = _ingest(workspace, sample_md)
    assert first.segments >= 2
    assert not first.reused
    assert workspace.objects.exists(first.digest)

    second = _ingest(workspace, sample_md)
    assert second.reused
    assert second.revision_id == first.revision_id
    assert second.segments == first.segments

    # object bytes stored exactly once
    stats = workspace.objects.stats()
    assert stats["objects"] == 1


def test_changed_content_new_revision(workspace, sample_md) -> None:
    first = _ingest(workspace, sample_md)
    sample_md.write_text("# Report v2\n\nCompletely different text about hail damage.")
    second = _ingest(workspace, sample_md)
    assert not second.reused
    assert second.revision_id != first.revision_id
    detail = workspace.db.read(lambda conn: get_asset(conn, first.asset_id))
    assert detail["revision_id"] == second.revision_id
    assert len(detail["revisions"]) == 2


def test_deleted_asset_reingest_recovers(workspace, sample_md) -> None:
    result = _ingest(workspace, sample_md)
    workspace.db.write(lambda conn: soft_delete_asset(conn, result.asset_id))
    detail = workspace.db.read(lambda conn: get_asset(conn, result.asset_id))
    assert detail["deleted"] is True

    # re-ingest restores the existing revision as live (idempotent recovery)
    again = _ingest(workspace, sample_md)
    assert again.reused
    assert again.asset_id == result.asset_id
    detail = workspace.db.read(lambda conn: get_asset(conn, result.asset_id))
    assert detail["deleted"] is False
    assert detail["revision_id"] == result.revision_id


def test_ingest_missing_file_fails(workspace, tmp_path) -> None:
    from geomindlite.errors import GeoLiteError

    with pytest.raises(GeoLiteError, match="no such file"):
        _ingest(workspace, tmp_path / "ghost.md")


@pytest.mark.asyncio
async def test_ingest_via_api_job_flow(app, client, tmp_path):
    await client.post("/api/v1/workspace", json={"path": str(tmp_path / "ws")})
    # hashing embeddings so tests stay offline
    await client.put(
        "/api/v1/workspace/settings", json={"embedding_provider": "hashing"}
    )
    doc = tmp_path / "note.md"
    doc.write_text("# Note\n\nThe reservoir level is at seventy percent.")

    resp = await client.post("/api/v1/ingest", json={"path": str(doc)})
    assert resp.status_code == 202
    job_id = resp.json()["job_id"]

    body = None
    for _ in range(100):
        poll = await client.get(f"/api/v1/jobs/{job_id}")
        body = poll.json()
        if body["status"] in ("succeeded", "failed"):
            break
        await asyncio.sleep(0.02)
    assert body["status"] == "succeeded"
    assert body["result"]["segments"] >= 1
    assert body["result"]["reused"] is False

    listed = await client.get("/api/v1/assets")
    assets = listed.json()["assets"]
    assert len(assets) == 1
    assert assets[0]["segments"] == body["result"]["segments"]

    detail = await client.get(f"/api/v1/assets/{assets[0]['id']}")
    assert detail.status_code == 200
    assert detail.json()["digest"] == body["result"]["digest"]

    deleted = await client.delete(f"/api/v1/assets/{assets[0]['id']}")
    assert deleted.status_code == 200
    after = await client.get("/api/v1/assets")
    assert after.json()["assets"] == []
    with_deleted = await client.get("/api/v1/assets?include_deleted=true")
    assert len(with_deleted.json()["assets"]) == 1

    missing = await client.get("/api/v1/assets/nope")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "asset_not_found"


@pytest.mark.asyncio
async def test_ingest_is_available_without_manual_project_setup(app, client):
    health = (await client.get("/health")).json()
    assert health["project"]["configured"] is True
    assets = await client.get("/api/v1/assets")
    assert assets.status_code == 200
    assert assets.json()["assets"] == []


@pytest.mark.asyncio
async def test_ingest_unsupported_format(app, client, tmp_path):
    await client.post("/api/v1/workspace", json={"path": str(tmp_path / "ws")})
    blob = tmp_path / "x.bin"
    blob.write_bytes(b"\x00\x01")
    resp = await client.post("/api/v1/ingest", json={"path": str(blob)})
    assert resp.status_code == 202
    job_id = resp.json()["job_id"]
    body = None
    for _ in range(100):
        poll = await client.get(f"/api/v1/jobs/{job_id}")
        body = poll.json()
        if body["status"] in ("succeeded", "failed"):
            break
        await asyncio.sleep(0.02)
    assert body["status"] == "failed"
    assert body["error_code"] == "unsupported_format"
