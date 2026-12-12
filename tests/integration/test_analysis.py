from __future__ import annotations

import asyncio

import pytest

from geomindlite.scenes.adapter import FakeAdapter

pytestmark = pytest.mark.asyncio

ROI = {
    "type": "Polygon",
    "coordinates": [[[48, 30], [48.05, 30], [48.05, 30.05], [48, 30.05], [48, 30]]],
}


async def wait_job(client, job_id):
    for _ in range(300):
        response = await client.get(f"/api/v1/jobs/{job_id}")
        assert response.status_code == 200
        job = response.json()
        if job["status"] in {"succeeded", "failed", "cancelled"}:
            return job
        await asyncio.sleep(0.02)
    raise AssertionError("background job did not finish")


async def seed_scene(app, client, tmp_path):
    await client.post("/api/v1/workspace", json={"path": str(tmp_path / "workspace")})
    roi = await client.post("/api/v1/rois", json={"name": "Field", "geometry": ROI})
    assert roi.status_code == 200
    app.state.core.fake_scenes_adapter = FakeAdapter("landsat", scenes=1)
    response = await client.post("/api/v1/data/download", json={
        "roi_id": roi.json()["id"], "sensor": "landsat",
        "date_from": "2024-06-01", "date_to": "2024-06-30",
        "scene_id": "landsat-fake-000",
    })
    assert response.status_code == 202
    job = await wait_job(client, response.json()["job_id"])
    assert job["status"] == "succeeded", job
    return roi.json()["id"]


async def test_layer_catalogue_statistics_and_index(app, client, tmp_path):
    await seed_scene(app, client, tmp_path)
    layers = (await client.get("/api/v1/layers")).json()["layers"]
    assert {layer["band"] for layer in layers} == {"red", "green", "blue", "nir"}
    selected = [next(x["id"] for x in layers if x["band"] == band) for band in ("red", "nir")]
    queued = await client.post("/api/v1/analysis/statistics", json={"layer_ids": selected})
    job = await wait_job(client, queued.json()["job_id"])
    assert job["status"] == "succeeded", job
    assert len(job["result"]["results"]) == 2
    assert all(x["count"] == 256 * 256 for x in job["result"]["results"])

    red, nir = selected
    queued = await client.post("/api/v1/analysis/index", json={
        "index": "ndvi", "red_layer_id": red, "nir_layer_id": nir,
    })
    job = await wait_job(client, queued.json()["job_id"])
    assert job["status"] == "succeeded", job
    assert job["result"]["band"] == "ndvi"
    assert job["result"]["metadata"]["inputs"] == selected


async def test_time_series_rgb_style_and_tile(app, client, tmp_path):
    await seed_scene(app, client, tmp_path)
    layers = (await client.get("/api/v1/layers")).json()["layers"]
    selected = [x["id"] for x in layers if x["band"] in {"red", "nir"}]
    queued = await client.post("/api/v1/analysis/time-series", json={
        "layer_ids": selected, "point": [15.005, 45.14],
    })
    job = await wait_job(client, queued.json()["job_id"])
    assert job["status"] == "succeeded", job
    assert all(x["value"] is not None for x in job["result"]["observations"])

    red = next(x for x in layers if x["band"] == "red")
    style = await client.patch(f"/api/v1/layers/{red['id']}/style", json={
        "style": {"renderer": "rgb", "rgb_bands": ["red", "green", "blue"], "opacity": 0.8},
    })
    assert style.status_code == 200
    tile = await client.get(f"/api/v1/data/layers/{red['id']}/tiles/4/8/5.png")
    assert tile.status_code == 200
    assert tile.content.startswith(b"\x89PNG")


async def test_time_series_rejects_two_targets(app, client, tmp_path):
    await seed_scene(app, client, tmp_path)
    layer = (await client.get("/api/v1/layers")).json()["layers"][0]
    response = await client.post("/api/v1/analysis/time-series", json={
        "layer_ids": [layer["id"]], "point": [15, 45], "roi_id": "missing",
    })
    assert response.status_code == 422


async def test_roi_statistics_and_time_series(app, client, tmp_path):
    await seed_scene(app, client, tmp_path)
    roi_geometry = {
        "type": "Polygon",
        "coordinates": [[
            [15.002, 45.138], [15.012, 45.138], [15.012, 45.146],
            [15.002, 45.146], [15.002, 45.138],
        ]],
    }
    roi = await client.post(
        "/api/v1/rois", json={"name": "Raster footprint", "geometry": roi_geometry}
    )
    assert roi.status_code == 200
    roi_id = roi.json()["id"]
    layers = (await client.get("/api/v1/layers")).json()["layers"]
    selected = [next(x["id"] for x in layers if x["band"] == band) for band in ("red", "nir")]

    queued = await client.post("/api/v1/analysis/statistics", json={
        "layer_ids": [selected[0]], "roi_id": roi_id,
    })
    stats = await wait_job(client, queued.json()["job_id"])
    assert stats["status"] == "succeeded", stats
    assert 0 < stats["result"]["results"][0]["count"] < 256 * 256

    queued = await client.post("/api/v1/analysis/time-series", json={
        "layer_ids": selected, "roi_id": roi_id,
    })
    series = await wait_job(client, queued.json()["job_id"])
    assert series["status"] == "succeeded", series
    observations = series["result"]["observations"]
    assert observations
    assert all(item["value"] is not None for item in observations)


async def test_saved_skill_executes_against_real_analysis_services(app, client, tmp_path):
    await client.post("/api/v1/workspace", json={"path": str(tmp_path / "workspace")})
    roi = await client.post("/api/v1/rois", json={"name": "Synthetic field", "geometry": ROI})
    assert roi.status_code == 200
    app.state.core.fake_scenes_adapter = FakeAdapter("landsat", scenes=1)
    downloaded = await client.post("/api/v1/data/download", json={
        "roi_id": roi.json()["id"], "sensor": "landsat",
        "date_from": "2024-06-01", "date_to": "2024-06-30",
        "scene_id": "landsat-fake-000",
    })
    assert downloaded.status_code == 202
    ingest_job = await wait_job(client, downloaded.json()["job_id"])
    assert ingest_job["status"] == "succeeded", ingest_job

    layers = (await client.get("/api/v1/layers")).json()["layers"]
    red_id = next(item["id"] for item in layers if item["band"] == "red")
    definition = {
        "schema_version": 1,
        "name": "Synthetic field statistics",
        "description": "Compute statistics for a deterministic raster fixture.",
        "steps": [{"action": "statistics", "params": {"layer_ids": [red_id]}}],
    }
    saved = await client.post("/api/v1/skills", json={"definition": definition})
    assert saved.status_code == 200, saved.text
    skill = saved.json()

    started = await client.post(f"/api/v1/skills/{skill['id']}/run")
    assert started.status_code == 202
    job = await wait_job(client, started.json()["job_id"])
    assert job["status"] == "succeeded", job
    assert job["result"]["steps"][0]["action"] == "statistics"
    assert job["result"]["steps"][0]["result"]["results"][0]["count"] == 256 * 256

    history = await client.get(f"/api/v1/skills/{skill['id']}/runs")
    assert history.status_code == 200
    assert history.json()["runs"][0]["status"] == "succeeded"


async def test_layer_manager_metadata_bounds_rename_and_delete(app, client, tmp_path):
    await seed_scene(app, client, tmp_path)
    layers = (await client.get("/api/v1/layers")).json()["layers"]
    layer = next(item for item in layers if item["band"] == "red")

    bounds = await client.get(f"/api/v1/layers/{layer['id']}/bounds")
    assert bounds.status_code == 200
    west, south, east, north = bounds.json()["bounds"]
    assert west < east and south < north
    assert 14.9 < west < 15.1 and 45.0 < south < 45.2

    renamed = await client.patch(
        f"/api/v1/layers/{layer['id']}", json={"name": "Red reflectance"}
    )
    assert renamed.status_code == 200
    assert renamed.json()["name"] == "Red reflectance"
    assert (await client.get("/api/v1/layers")).json()["layers"][0]["name"] != ""

    deleted = await client.delete(f"/api/v1/layers/{layer['id']}")
    assert deleted.status_code == 200
    missing = await client.get(f"/api/v1/layers/{layer['id']}")
    assert missing.status_code == 404
