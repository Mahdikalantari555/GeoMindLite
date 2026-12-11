"""Scene acquisition: ROI CRUD, fake download flow, tiles, registry."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from geomindlite.scenes.adapter import SENSORS, FakeAdapter, build_adapter
from geomindlite.scenes.service import bundle_digest


ROI_GEOMETRY = {
    "type": "Polygon",
    "coordinates": [
        [[48.0, 30.0], [48.05, 30.0], [48.05, 30.05], [48.0, 30.05], [48.0, 30.0]]
    ],
}


def _inject_fake(app, tmp_path) -> FakeAdapter:
    adapter = FakeAdapter("landsat", scenes=2)
    app.state.core.fake_scenes_adapter = adapter
    return adapter


@pytest.mark.asyncio
async def test_roi_crud(app, client, tmp_path):
    await client.post("/api/v1/workspace", json={"path": str(tmp_path / "ws")})

    created = await client.post(
        "/api/v1/rois",
        json={"name": "Field A", "geometry": ROI_GEOMETRY},
    )
    assert created.status_code == 200
    roi_id = created.json()["id"]

    listed = await client.get("/api/v1/rois")
    assert listed.json()["rois"][0]["id"] == roi_id

    bad = await client.post(
        "/api/v1/rois", json={"name": "Point", "geometry": {"type": "Point", "coordinates": [1, 2]}}
    )
    assert bad.status_code == 400
    assert bad.json()["error"]["code"] == "invalid_geometry"

    gone = await client.delete(f"/api/v1/rois/{roi_id}")
    assert gone.status_code == 200
    after = await client.get("/api/v1/rois")
    assert after.json()["rois"] == []

    missing = await client.delete("/api/v1/rois/none")
    assert missing.status_code == 404


@pytest.mark.asyncio
async def test_sensor_registry() -> None:
    assert set(SENSORS) == {
        "landsat", "sentinel-2", "sentinel-1", "sentinel-1-rtc", "hls-l30", "hls-s30"
    }
    from geomindlite.errors import GeoLiteError

    with pytest.raises(GeoLiteError) as exc_info:
        build_adapter("nope")
    assert exc_info.value.code == "unsupported_sensor"


@pytest.mark.asyncio
async def test_download_job_flow(app, client, tmp_path):
    await client.post("/api/v1/workspace", json={"path": str(tmp_path / "ws")})
    roi = await client.post(
        "/api/v1/rois", json={"name": "Field A", "geometry": ROI_GEOMETRY}
    )
    roi_id = roi.json()["id"]
    adapter = _inject_fake(app, tmp_path)

    resp = await client.post(
        "/api/v1/data/download",
        json={
            "roi_id": roi_id,
            "sensor": "landsat",
            "date_from": "2024-06-01",
            "date_to": "2024-06-30",
            "scene_id": "landsat-fake-000",
        },
    )
    assert resp.status_code == 202
    job_id = resp.json()["job_id"]

    body = None
    for _ in range(200):
        poll = await client.get(f"/api/v1/jobs/{job_id}")
        body = poll.json()
        if body["status"] in ("succeeded", "failed"):
            break
        await asyncio.sleep(0.02)
    assert body["status"] == "succeeded", body
    assert body["result"]["reused"] is False
    digest = body["result"]["digest"]
    assert len(digest) == 64

    scenes = (await client.get(f"/api/v1/data/scenes?roi_id={roi_id}")).json()
    assert len(scenes["scenes"]) == 1
    assert scenes["scenes"][0]["digest"] == digest
    assert scenes["scenes"][0]["asset_id"] == body["result"]["asset_id"]
    assert Path(scenes["scenes"][0]["directory"]).is_dir()

    # idempotent re-download: same registration, adapter not called again
    downloads_before = list(adapter.downloads)
    resp = await client.post(
        "/api/v1/data/download",
        json={
            "roi_id": roi_id,
            "sensor": "landsat",
            "date_from": "2024-06-01",
            "date_to": "2024-06-30",
            "scene_id": "landsat-fake-000",
        },
    )
    job_id = resp.json()["job_id"]
    for _ in range(200):
        poll = await client.get(f"/api/v1/jobs/{job_id}")
        body = poll.json()
        if body["status"] in ("succeeded", "failed"):
            break
        await asyncio.sleep(0.02)
    assert body["result"]["reused"] is True
    assert list(adapter.downloads) == downloads_before


@pytest.mark.asyncio
async def test_search_route_with_fake(app, client, tmp_path):
    await client.post("/api/v1/workspace", json={"path": str(tmp_path / "ws")})
    roi = await client.post(
        "/api/v1/rois", json={"name": "Field A", "geometry": ROI_GEOMETRY}
    )
    _inject_fake(app, tmp_path)
    resp = await client.post(
        "/api/v1/data/search",
        json={
            "roi_id": roi.json()["id"],
            "sensor": "landsat",
            "date_from": "2024-06-01",
            "date_to": "2024-06-30",
        },
    )
    assert resp.status_code == 200
    scenes = resp.json()["scenes"]
    assert len(scenes) == 2
    assert scenes[0]["sensor"] == "landsat"

    bad = await client.post(
        "/api/v1/data/search",
        json={
            "roi_id": roi.json()["id"],
            "sensor": "unknown-x",
            "date_from": "2024-06-01",
            "date_to": "2024-06-30",
        },
    )
    assert bad.status_code == 400
    assert bad.json()["error"]["code"] == "unsupported_sensor"


@pytest.mark.asyncio
async def test_tile_serving_and_cache(app, client, tmp_path):
    await client.post("/api/v1/workspace", json={"path": str(tmp_path / "ws")})
    roi = await client.post(
        "/api/v1/rois", json={"name": "Field A", "geometry": ROI_GEOMETRY}
    )
    roi_id = roi.json()["id"]
    _inject_fake(app, tmp_path)
    resp = await client.post(
        "/api/v1/data/download",
        json={
            "roi_id": roi_id,
            "sensor": "landsat",
            "date_from": "2024-06-01",
            "date_to": "2024-06-30",
            "scene_id": "landsat-fake-000",
        },
    )
    job_id = resp.json()["job_id"]
    for _ in range(200):
        poll = await client.get(f"/api/v1/jobs/{job_id}")
        body = poll.json()
        if body["status"] in ("succeeded", "failed"):
            break
        await asyncio.sleep(0.02)
    scene_row = (await client.get(f"/api/v1/data/scenes?roi_id={roi_id}")).json()[
        "scenes"
    ][0]["id"]

    tile = await client.get(f"/api/v1/data/tiles/{scene_row}/4/8/5.png")
    assert tile.status_code == 200
    assert tile.headers["content-type"] == "image/png"
    assert tile.content[:4] == b"\x89PNG"

    cache_dir = tmp_path / "ws" / "cache" / "tiles"
    assert any(cache_dir.rglob("*.png")), "tile cached on disk"

    rgb = await client.get(f"/api/v1/data/tiles/{scene_row}/4/8/5.png?bands=red,green,blue")
    assert rgb.status_code == 200

    out_of_range = await client.get(f"/api/v1/data/tiles/{scene_row}/4/15/15.png")
    assert out_of_range.status_code == 200  # empty tile, not an error

    missing_band = await client.get(
        f"/api/v1/data/tiles/{scene_row}/4/8/5.png?bands=swir"
    )
    assert missing_band.status_code == 404

    unknown = await client.get("/api/v1/data/tiles/nope/4/8/5.png")
    assert unknown.status_code == 404


def test_bundle_digest_stable(tmp_path: Path) -> None:
    from geomindlite.scenes.adapter import DownloadOutcome

    a = tmp_path / "a"
    a.mkdir()
    (a / "red.tif").write_bytes(b"x")
    (a / "blue.tif").write_bytes(b"y")
    outcome_a = DownloadOutcome(scene_id="s", directory=a, files=[a / "red.tif", a / "blue.tif"])
    outcome_b = DownloadOutcome(scene_id="s", directory=a, files=[a / "blue.tif", a / "red.tif"])
    assert bundle_digest(outcome_a) == bundle_digest(outcome_b)


@pytest.mark.asyncio
async def test_basemap_failure_envelope(monkeypatch):
    import httpx

    from geomindlite.server.app import create_app

    # point the allowlisted upstream at a dead local port: real connect error
    monkeypatch.setattr(
        "geomindlite.server.routers.basemap._UPSTREAM",
        "http://127.0.0.1:9/{z}/{x}/{y}.png",
    )
    app = create_app()
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        client = httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1")
        resp = await client.get("/api/v1/basemap/4/8/5.png")
        assert resp.status_code == 502
        assert resp.json()["error"]["code"] == "basemap_unavailable"
        await client.aclose()


@pytest.mark.asyncio
async def test_basemap_invalid_z(client):
    resp = await client.get("/api/v1/basemap/99/8/5.png")
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "invalid_tile"
