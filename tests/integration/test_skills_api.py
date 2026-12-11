from __future__ import annotations

import asyncio

import pytest

from geomindlite.scenes.adapter import FakeAdapter


pytestmark = pytest.mark.asyncio

ROI = {
    "type": "Polygon",
    "coordinates": [[[15.0, 45.13], [15.03, 45.13], [15.03, 45.16], [15.0, 45.16], [15.0, 45.13]]],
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
