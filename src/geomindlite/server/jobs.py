"""Persistent background job registry.

Job state is committed to the workspace database before it is broadcast.
Pending/running jobs are reconciled as interrupted on process restart.
"""
from __future__ import annotations

import asyncio
import concurrent.futures
import json
import logging
import threading
import time
import uuid
from collections import OrderedDict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field, replace
from typing import Any

from anyio import to_thread

from geomindlite.errors import GeoLiteError
from geomindlite.server.events import EventBus
from geomindlite.storage.database import Database

log = logging.getLogger("geomindlite.jobs")
_DEFAULT_BOUND = 1000
_RESULT_LIMIT = 8 * 1024 * 1024


@dataclass
class JobHandle:
    """Thread-safe progress and cancellation interface supplied to a worker."""
    job_id: str
    _set: Callable[..., None]
    _cancel_event: threading.Event = field(default_factory=threading.Event, repr=False)

    def raise_if_cancelled(self) -> None:
        if self._cancel_event.is_set():
            raise asyncio.CancelledError()

    def set_progress(self, progress: float, stage: str | None = None) -> None:
        self._set(progress=progress, stage=stage)


@dataclass
class Job:
    job_id: str
    kind: str
    parent_run_id: str | None = None
    cancel_event: threading.Event = field(default_factory=threading.Event, repr=False)
    status: str = "pending"
    progress: float = 0.0
    stage: str | None = None
    result: Any = None
    error_code: str | None = None
    correlation_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    task: asyncio.Task[None] | None = field(default=None, repr=False)
    pending_updates: list[concurrent.futures.Future] = field(default_factory=list, repr=False)

    TERMINAL = ("succeeded", "failed", "cancelled")

    @property
    def is_terminal(self) -> bool:
        return self.status in self.TERMINAL

    def public(self, include_result: bool) -> dict[str, Any]:
        value: dict[str, Any] = {
            "job_id": self.job_id, "kind": self.kind, "status": self.status,
            "parent_run_id": self.parent_run_id,
            "progress": round(self.progress, 4), "stage": self.stage,
            "error_code": self.error_code, "correlation_id": self.correlation_id,
            "created_at": self.created_at, "updated_at": self.updated_at,
        }
        if include_result and self.is_terminal:
            value["result"] = self.result
        return value

    def event(self) -> dict[str, Any]:
        return {
            "type": "job", "job_id": self.job_id, "kind": self.kind,
            "status": self.status, "progress": round(self.progress, 4),
            "stage": self.stage, "error_code": self.error_code,
        }


class JobRegistry:
    def __init__(self, bus: EventBus, bound: int = _DEFAULT_BOUND) -> None:
        self._bus = bus
        self._bound = bound
        self._jobs: OrderedDict[str, Job] = OrderedDict()
        self._lock = threading.Lock()
        self._update_lock = asyncio.Lock()
        self._db: Database | None = None
        self._loop: asyncio.AbstractEventLoop | None = None

    async def configure(self, db: Database) -> None:
        """Restore bounded history and reconcile non-resumable work after restart."""
        self._db = db
        self._loop = asyncio.get_running_loop()
        now = time.time()

        def reconcile(conn) -> None:
            conn.execute(
                "UPDATE background_job SET status='failed',stage='interrupted',"
                "error_code='job_interrupted',updated_at=? "
                "WHERE status IN ('pending','running')",
                (now,),
            )
            conn.execute(
                "UPDATE agent_run SET status='interrupted',error_code='run_interrupted',"
                "updated_at=? WHERE status IN ('pending','running')",
                (now,),
            )
            conn.execute(
                "UPDATE agent_approval SET status='expired',resolved_at=? "
                "WHERE status='pending' AND run_id IN "
                "(SELECT run_id FROM agent_run WHERE status='interrupted')",
                (now,),
            )
            conn.execute(
                "DELETE FROM background_job WHERE status IN ('succeeded','failed','cancelled') "
                "AND job_id NOT IN (SELECT job_id FROM background_job "
                "WHERE status IN ('succeeded','failed','cancelled') "
                "ORDER BY updated_at DESC LIMIT ?)",
                (self._bound,),
            )
            conn.execute(
                "DELETE FROM agent_run WHERE status IN "
                "('completed','failed','cancelled','interrupted') "
                "AND run_id NOT IN (SELECT run_id FROM agent_run "
                "WHERE status IN ('completed','failed','cancelled','interrupted') "
                "ORDER BY updated_at DESC LIMIT ?)",
                (self._bound,),
            )

        await to_thread.run_sync(lambda: db.write(reconcile))
        rows = await to_thread.run_sync(lambda: db.read(lambda conn: [
            dict(row) for row in conn.execute(
                "SELECT * FROM background_job ORDER BY created_at DESC LIMIT ?",
                (self._bound,),
            ).fetchall()
        ]))
        restored: OrderedDict[str, Job] = OrderedDict()
        for row in reversed(rows):
            interrupted = row["error_code"] == "job_interrupted"
            try:
                result = json.loads(row["result"]) if row["result"] is not None else None
            except json.JSONDecodeError:
                result, interrupted = None, True
            restored[row["job_id"]] = Job(
                job_id=row["job_id"], kind=row["kind"],
                parent_run_id=row["parent_run_id"],
                status="failed" if interrupted else row["status"],
                progress=float(row["progress"]),
                stage="interrupted" if interrupted else row["stage"],
                result=result,
                error_code="job_interrupted" if interrupted else row["error_code"],
                correlation_id=row["correlation_id"],
                created_at=float(row["created_at"]),
                updated_at=now if interrupted else float(row["updated_at"]),
            )
        with self._lock:
            self._jobs = restored

    async def submit(
        self, kind: str, fn: Callable[[JobHandle], Awaitable[Any]], *,
        job_id: str | None = None, parent_run_id: str | None = None,
    ) -> str:
        job = Job(
            job_id=job_id or uuid.uuid4().hex[:16],
            kind=kind,
            parent_run_id=parent_run_id,
        )
        registration = asyncio.create_task(self._register(job, fn))
        try:
            await asyncio.shield(registration)
        except asyncio.CancelledError:
            # Finish durable registration before propagating caller cancellation.
            # Agent-run cancellation can then discover and cancel this child job.
            try:
                await asyncio.shield(registration)
            except Exception:
                log.exception("job %s registration failed after caller cancellation", job.job_id)
            raise
        return job.job_id

    async def _register(
        self, job: Job, fn: Callable[[JobHandle], Awaitable[Any]]
    ) -> None:
        with self._lock:
            if job.job_id in self._jobs:
                raise GeoLiteError("job_conflict", "Job ID already exists.", http_status=409)
            if len(self._jobs) >= self._bound:
                self._evict_locked()
            self._jobs[job.job_id] = job
        try:
            await self._persist(job)
            loop = asyncio.get_running_loop()
            self._loop = loop
            job.task = loop.create_task(self._run(job, fn))
            self._publish(job)
        except Exception:
            with self._lock:
                self._jobs.pop(job.job_id, None)
            raise

    async def _run(self, job: Job, fn: Callable[[JobHandle], Awaitable[Any]]) -> None:
        handle = JobHandle(
            job.job_id,
            lambda **fields: self._schedule_update(job, **fields),
            job.cancel_event,
        )
        try:
            handle.raise_if_cancelled()
            await self._update(job, status="running")
            handle.raise_if_cancelled()
            result = await fn(handle)
        except asyncio.CancelledError:
            await self._flush_updates(job)
            await self._update(job, status="cancelled", stage="cancelled")
            raise
        except GeoLiteError as exc:
            await self._flush_updates(job)
            log.info("job %s failed: %s [cid=%s]", job.job_id, exc.message, job.correlation_id)
            await self._update(job, status="failed", error_code=exc.code)
        except Exception as exc:  # noqa: BLE001 — redact raw details from clients
            await self._flush_updates(job)
            log.error("job %s crashed [cid=%s]", job.job_id, job.correlation_id, exc_info=exc)
            await self._update(job, status="failed", error_code="job_failed")
        else:
            await self._flush_updates(job)
            await self._update(job, status="succeeded", progress=1.0, result=result)

    def _schedule_update(self, job: Job, **fields: Any) -> None:
        loop = self._loop
        if loop is None or loop.is_closed():
            return
        future = asyncio.run_coroutine_threadsafe(self._update(job, **fields), loop)
        with self._lock:
            job.pending_updates.append(future)

    async def _flush_updates(self, job: Job) -> None:
        with self._lock:
            pending, job.pending_updates = job.pending_updates, []
        if pending:
            await asyncio.gather(
                *(asyncio.wrap_future(item) for item in pending),
                return_exceptions=False,
            )

    async def _update(self, job: Job, **fields: Any) -> None:
        async with self._update_lock:
            with self._lock:
                if job.is_terminal:
                    return
            candidate = replace(job, pending_updates=[])
            for key, value in fields.items():
                setattr(candidate, key, value)
            candidate.updated_at = time.time()
            await self._persist(candidate)
            with self._lock:
                job.status = candidate.status
                job.progress = candidate.progress
                job.stage = candidate.stage
                job.result = candidate.result
                job.error_code = candidate.error_code
                job.updated_at = candidate.updated_at
            self._publish(job)

    async def _persist(self, job: Job) -> None:
        if self._db is None:
            return
        result_json = None
        if job.is_terminal and job.result is not None:
            result_json = json.dumps(
                job.result, ensure_ascii=False, separators=(",", ":"), default=str
            )
            if len(result_json.encode("utf-8")) > _RESULT_LIMIT:
                result_json = json.dumps({"error_code": "job_result_too_large"})
                job.result = {"error_code": "job_result_too_large"}
                job.error_code = job.error_code or "job_result_too_large"
        values = (
            job.job_id, job.kind, job.status, job.progress, job.stage, result_json,
            job.error_code, job.correlation_id, job.created_at, job.updated_at,
            job.parent_run_id,
        )
        db = self._db

        def persist(conn) -> None:
            conn.execute(
                """INSERT INTO background_job
                (job_id,kind,status,progress,stage,result,error_code,correlation_id,
                 created_at,updated_at,parent_run_id)
                VALUES (?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(job_id) DO UPDATE SET
                  status=excluded.status, progress=excluded.progress, stage=excluded.stage,
                  result=excluded.result, error_code=excluded.error_code,
                  updated_at=excluded.updated_at,parent_run_id=excluded.parent_run_id
                """,
                values,
            )
            conn.execute(
                "DELETE FROM background_job WHERE status IN ('succeeded','failed','cancelled') "
                "AND job_id NOT IN (SELECT job_id FROM background_job "
                "WHERE status IN ('succeeded','failed','cancelled') "
                "ORDER BY updated_at DESC LIMIT ?)",
                (self._bound,),
            )

        await to_thread.run_sync(lambda: db.write(persist))

    def _publish(self, job: Job) -> None:
        self._bus.publish(job.event())

    def _evict_locked(self) -> None:
        oldest_terminal = next(
            (job_id for job_id, job in self._jobs.items() if job.is_terminal),
            None,
        )
        if oldest_terminal is not None:
            self._jobs.pop(oldest_terminal, None)

    def get(self, job_id: str, *, include_result: bool = True) -> dict[str, Any] | None:
        with self._lock:
            job = self._jobs.get(job_id)
        return job.public(include_result) if job else None

    def snapshot(self) -> list[dict[str, Any]]:
        with self._lock:
            jobs = list(self._jobs.values())
        return [job.public(include_result=False) for job in jobs]

    async def cancel(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            job = self._jobs.get(job_id)
            task = job.task if job is not None else None
            terminal = job.is_terminal if job is not None else True
            cancel_requested = job.cancel_event.is_set() if job is not None else False
            if job is not None and not terminal:
                job.cancel_event.set()
        if job is None:
            return None
        if terminal:
            return job.public(include_result=True)
        if task is None:
            await self._update(job, status="cancelled", stage="cancelled")
            return self.get(job_id)
        if not cancel_requested:
            task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        if not job.is_terminal:
            await self._update(job, status="cancelled", stage="cancelled")
        return self.get(job_id)

    async def shutdown(self, timeout: float = 5.0) -> None:
        with self._lock:
            jobs = list(self._jobs.values())
            tasks = [job.task for job in jobs if job.task and not job.task.done()]
            cancellable = [
                job.task for job in jobs
                if job.task and not job.task.done() and not job.is_terminal
            ]
        for task in cancellable:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
