"""Jobs + SSE integration: 202 semantics, redaction, eviction, stream."""

from __future__ import annotations

import asyncio
import json

import pytest

from geomindlite.server.events import EventBus
from geomindlite.server.jobs import JobRegistry

pytestmark = pytest.mark.asyncio


def _sse_scope() -> dict:
    return {
        "type": "http",
        "asgi": {"version": "3.0"},
        "method": "GET",
        "path": "/api/v1/events",
        "headers": [(b"host", b"127.0.0.1")],
        "query_string": b"",
        "server": ("test", 80),
        "scheme": "http",
        "client": ("test", 1),
    }


async def test_job_lifecycle_and_result_redaction_on_sse(app):
    """Raw-ASGI SSE test: httpx ASGITransport buffers whole responses, so it
    cannot observe an infinite event stream — we drive the ASGI app directly
    and read frames as the bus delivers them."""
    async with app.router.lifespan_context(app):  # attaches the event bus loop
        core = app.state.core
        frames: list[bytes] = []
        got_start = asyncio.Event()
        got_done = asyncio.Event()
        response_started = False

        async def receive():
            await asyncio.sleep(30)  # stay "connected" until the test cancels
            return {"type": "http.disconnect"}

        async def send(message):
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
                got_start.set()
            elif message["type"] == "http.response.body":
                frames.append(message.get("body", b""))
                text = b"".join(frames).decode()
                if '"status":"succeeded"' in text or '"status": "succeeded"' in text:
                    got_done.set()

        task = asyncio.create_task(app(_sse_scope(), receive, send))
        try:
            await asyncio.wait_for(got_start.wait(), timeout=3)
            assert response_started
            await asyncio.sleep(0.05)  # subscriber attaches

            async def work(handle):
                await asyncio.sleep(0.15)
                handle.set_progress(0.5, stage="halfway")
                await asyncio.sleep(0.15)
                return {"typed": "result"}

            job_id = core.jobs.submit("probe", work)
            await asyncio.wait_for(got_done.wait(), timeout=5)

            text = b"".join(frames).decode()
            events = [
                json.loads(line[6:])
                for line in text.splitlines()
                if line.startswith("data: ")
            ]
            mine = [e for e in events if e.get("job_id") == job_id]
            assert mine, "expected SSE events for the job"
            statuses = [e["status"] for e in mine]
            assert statuses[0] in ("pending", "running")
            assert statuses[-1] == "succeeded"
            # SSE never carries results or exception text
            assert all("result" not in e for e in mine)
            assert any(e.get("stage") == "halfway" for e in mine)
            assert all("typed" not in json.dumps(e) for e in mine)
        finally:
            task.cancel()

        # GET carries the typed result
        body = core.jobs.get(job_id)
        assert body["status"] == "succeeded"
        assert body["result"] == {"typed": "result"}


async def test_failed_job_hides_exception_text(app, client):
    core = app.state.core

    async def boom(handle):
        raise RuntimeError("secret internals leaked /home/x/y")

    job_id = core.jobs.submit("boom", boom)
    for _ in range(50):
        body = core.jobs.get(job_id)
        if body and body["status"] == "failed":
            break
        await asyncio.sleep(0.02)
    assert body["status"] == "failed"
    assert body["error_code"] == "job_failed"
    assert "secret internals" not in json.dumps(body)

    resp = await client.get(f"/api/v1/jobs/{job_id}")
    assert "secret internals" not in resp.text


async def test_job_not_found_envelope(client):
    resp = await client.get("/api/v1/jobs/doesnotexist")
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "job_not_found"


async def test_registry_evicts_oldest_terminal_only(app):
    core = app.state.core
    registry = JobRegistry(EventBus(), bound=4)

    async def instant(handle):
        return None

    async def slow(handle):
        await asyncio.sleep(10)

    done_ids = [registry.submit("t", instant) for _ in range(3)]
    running_id = registry.submit("slow", slow)
    await asyncio.sleep(0.05)  # let instant jobs reach terminal state
    extra_id = registry.submit("t", instant)  # forces eviction of oldest

    assert registry.get(done_ids[0]) is None, "oldest terminal evicted"
    assert registry.get(done_ids[1]) is not None
    assert registry.get(running_id) is not None, "running never evicted"
    assert registry.get(extra_id) is not None

    running = [j for j in registry.snapshot() if j["status"] == "running"]
    assert len(running) == 1
    # clean up the sleeping task
    job = core.jobs  # noqa: F841
    await asyncio.sleep(0)


async def test_geolite_error_code_surfaces(app):
    from geomindlite.errors import GeoLiteError
    from geomindlite.server.jobs import JobRegistry

    registry = JobRegistry(EventBus(), bound=10)

    async def fail(handle):
        raise GeoLiteError("ingest_bad_format", "bad format", http_status=400)

    job_id = registry.submit("f", fail)
    for _ in range(50):
        body = registry.get(job_id)
        if body and body["status"] == "failed":
            break
        await asyncio.sleep(0.02)
    assert body["error_code"] == "ingest_bad_format"
