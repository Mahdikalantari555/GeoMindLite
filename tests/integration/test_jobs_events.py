"""Jobs + SSE integration: 202 semantics, redaction, eviction, stream."""

from __future__ import annotations

import asyncio
import json

import pytest

from geomindlite.server.events import EventBus
from geomindlite.server.jobs import Job, JobRegistry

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

            job_id = await core.jobs.submit("probe", work)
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

    job_id = await core.jobs.submit("boom", boom)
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

    done_ids = [
        await registry.submit("t", instant, job_id=f"done-{index}")
        for index in range(3)
    ]
    running_id = await registry.submit("slow", slow, job_id="slow-job")
    for _ in range(50):
        if all(registry.get(job_id)["status"] == "succeeded" for job_id in done_ids):
            break
        await asyncio.sleep(0.02)
    assert all(registry.get(job_id)["status"] == "succeeded" for job_id in done_ids)
    extra_id = await registry.submit("t", instant, job_id="extra-job")  # force one eviction

    assert registry.get(done_ids[0]) is None, "oldest terminal evicted"
    assert registry.get(done_ids[1]) is not None, (
        f"jobs after eviction: {registry.snapshot()}; IDs: {done_ids}"
    )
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

    job_id = await registry.submit("f", fail)
    for _ in range(50):
        body = registry.get(job_id)
        if body and body["status"] == "failed":
            break
        await asyncio.sleep(0.02)
    assert body["error_code"] == "ingest_bad_format"


async def test_job_history_survives_registry_restart(app, tmp_path):
    from geomindlite.server.jobs import JobRegistry

    core = app.state.core
    from geomindlite.workspace import create_workspace
    workspace = create_workspace(tmp_path / "durable-workspace")
    await core.install_workspace(workspace)

    async def work(handle):
        handle.set_progress(0.75, stage="persisted-stage")
        return {"answer": 42}

    job_id = await core.jobs.submit("durable-probe", work)
    for _ in range(100):
        body = core.jobs.get(job_id)
        if body and body["status"] == "succeeded":
            break
        await asyncio.sleep(0.02)
    assert body["result"] == {"answer": 42}

    restored = JobRegistry(EventBus())
    await restored.configure(workspace.db)
    recovered = restored.get(job_id)
    assert recovered is not None
    assert recovered["status"] == "succeeded"
    assert recovered["result"] == {"answer": 42}
    assert recovered["stage"] == "persisted-stage"


async def test_restart_marks_orphaned_jobs_interrupted(app, tmp_path):
    from geomindlite.server.jobs import JobRegistry

    core = app.state.core
    from geomindlite.workspace import create_workspace
    workspace = create_workspace(tmp_path / "orphaned-workspace")
    await core.install_workspace(workspace)
    timestamp = 1234567890.0
    await core.write(lambda conn: conn.execute(
        "INSERT INTO background_job "
        "(job_id,kind,status,progress,correlation_id,created_at,updated_at) "
        "VALUES ('orphaned','probe','running',0.4,'cid',?,?)",
        (timestamp, timestamp),
    ))
    restored = JobRegistry(EventBus())
    await restored.configure(workspace.db)
    recovered = restored.get("orphaned")
    assert recovered is not None
    assert recovered["status"] == "failed"
    assert recovered["error_code"] == "job_interrupted"


async def test_job_parent_run_link_survives_registry_restart(app, tmp_path):
    from geomindlite.server.jobs import JobRegistry
    from geomindlite.workspace import create_workspace

    core = app.state.core
    workspace = create_workspace(tmp_path / "parent-job-workspace")
    await core.install_workspace(workspace)
    run_id = "parent-agent-run"
    await core.write(lambda conn: (
        conn.execute(
            "INSERT INTO conversation (id,title) VALUES (?,?)",
            ("parent-conversation", "Parent job"),
        ),
        conn.execute(
            "INSERT INTO agent_run "
            "(run_id,conversation_id,status,created_at,updated_at) "
            "VALUES (?,?,'running',1,1)",
            (run_id, "parent-conversation"),
        ),
    ))

    async def work(handle):
        handle.set_progress(0.5, stage="halfway")
        return {"ok": True}

    job_id = await core.jobs.submit("agent-child", work, parent_run_id=run_id)
    for _ in range(100):
        body = core.jobs.get(job_id)
        if body and body["status"] == "succeeded":
            break
        await asyncio.sleep(0.02)
    assert body["status"] == "succeeded"

    restored = JobRegistry(EventBus())
    await restored.configure(workspace.db)
    recovered = restored.get(job_id)
    assert recovered is not None
    assert recovered["parent_run_id"] == run_id


async def test_cancelling_agent_run_cancels_linked_child_jobs(app, client, tmp_path):
    import threading
    import time

    from anyio import to_thread

    from geomindlite.workspace import create_workspace

    core = app.state.core
    workspace = create_workspace(tmp_path / "cancel-child-jobs")
    await core.install_workspace(workspace)
    run_id = "cancel-parent-run"
    conversation_id = "cancel-parent-conversation"
    await core.write(lambda conn: (
        conn.execute(
            "INSERT INTO conversation (id,title) VALUES (?,?)",
            (conversation_id, "Cancel parent and children"),
        ),
        conn.execute(
            "INSERT INTO agent_run "
            "(run_id,conversation_id,status,created_at,updated_at) "
            "VALUES (?,?, 'pending',1,1)",
            (run_id, conversation_id),
        ),
    ))

    async def wait_forever(handle):
        await asyncio.Event().wait()

    started = threading.Event()
    finished = threading.Event()

    async def child_cpu_work(handle):
        def calculate():
            started.set()
            try:
                while True:
                    handle.raise_if_cancelled()
                    time.sleep(0.005)
            finally:
                finished.set()

        await to_thread.run_sync(calculate)

    await core.jobs.submit("agent-run", wait_forever, job_id=run_id)
    child_id = await core.jobs.submit(
        "agent-layer-statistics", child_cpu_work, parent_run_id=run_id
    )
    assert await asyncio.to_thread(started.wait, 1)
    response = await client.post(f"/api/v1/agent/runs/{run_id}/cancel")
    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"
    assert await asyncio.to_thread(finished.wait, 1)
    child = core.jobs.get(child_id)
    assert child is not None
    assert child["status"] == "cancelled"


async def test_restart_expires_pending_operation_approvals(app, tmp_path):
    from geomindlite.server.events import EventBus
    from geomindlite.server.jobs import JobRegistry
    from geomindlite.workspace import create_workspace

    workspace = create_workspace(tmp_path / "approval-restart")
    await app.state.core.install_workspace(workspace)
    await app.state.core.write(lambda conn: (
        conn.execute(
            "INSERT INTO conversation (id,title) VALUES (?,?)",
            ("approval-restart-conversation", "Approval restart"),
        ),
        conn.execute(
            "INSERT INTO agent_run "
            "(run_id,conversation_id,status,created_at,updated_at) "
            "VALUES ('approval-restart-run','approval-restart-conversation','running',1,1)"
        ),
        conn.execute(
            "INSERT INTO agent_approval "
            "(id,run_id,tool_name,summary,status,created_at) "
            "VALUES ('approval-restart-id','approval-restart-run','roi_create','{}','pending',1)"
        ),
    ))
    registry = JobRegistry(EventBus())
    await registry.configure(workspace.db)
    rows = await app.state.core.read(lambda conn: (
        conn.execute(
            "SELECT status FROM agent_run WHERE run_id='approval-restart-run'"
        ).fetchone()["status"],
        conn.execute(
            "SELECT status FROM agent_approval WHERE id='approval-restart-id'"
        ).fetchone()["status"],
    ))
    assert rows == ("interrupted", "expired")


async def test_pending_job_cancel_before_task_start_is_terminal_and_sticky():
    registry = JobRegistry(EventBus())
    job = Job(job_id="cancel-before-start", kind="test")
    registry._jobs[job.job_id] = job

    cancelled = await registry.cancel(job.job_id)
    assert cancelled is not None
    assert cancelled["status"] == "cancelled"

    async def must_not_run(handle):
        raise AssertionError("cancelled job worker must not execute")

    with pytest.raises(asyncio.CancelledError):
        await registry._run(job, must_not_run)
    assert registry.get(job.job_id)["status"] == "cancelled"


async def test_job_registration_finishes_when_submit_caller_is_cancelled(
    app, tmp_path, monkeypatch
):
    from geomindlite.workspace import create_workspace

    workspace = create_workspace(tmp_path / "cancelled-job-registration")
    await app.state.core.install_workspace(workspace)
    registry = app.state.core.jobs
    original_persist = registry._persist
    entered = asyncio.Event()
    release = asyncio.Event()

    async def delayed_persist(job):
        entered.set()
        await release.wait()
        await original_persist(job)

    monkeypatch.setattr(registry, "_persist", delayed_persist)

    async def wait_forever(handle):
        await asyncio.Event().wait()

    submission = asyncio.create_task(
        registry.submit("agent-child", wait_forever, job_id="cancelled-submit-child")
    )
    await asyncio.wait_for(entered.wait(), timeout=1)
    submission.cancel()
    release.set()
    with pytest.raises(asyncio.CancelledError):
        await submission

    result = await registry.cancel("cancelled-submit-child")
    assert result["status"] == "cancelled"


async def test_repeated_job_cancellation_is_idempotent():
    registry = JobRegistry(EventBus())
    started = asyncio.Event()
    finished = asyncio.Event()

    async def worker(handle):
        started.set()
        try:
            await asyncio.Event().wait()
        finally:
            finished.set()

    job_id = await registry.submit("repeat-cancel", worker)
    await started.wait()
    results = await asyncio.gather(
        registry.cancel(job_id),
        registry.cancel(job_id),
    )

    assert all(result is not None and result["status"] == "cancelled" for result in results)
    assert finished.is_set()
    assert registry.get(job_id)["status"] == "cancelled"
