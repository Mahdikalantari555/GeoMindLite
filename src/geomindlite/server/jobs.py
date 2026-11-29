"""Background job registry (gateway-core spec).

202 {job_id} → GET /jobs/{id}; SSE carries only id/status/progress/error_code.
Bounded registry: full ⇒ evict oldest TERMINAL job, never a running one
(audit G-030). Progress mutation is synchronized (G-029); terminal failure
exposes a stable code + correlation id, raw exception text stays in logs.
"""

from __future__ import annotations

import asyncio
import logging
import threading
import time
import uuid
from collections import OrderedDict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from geomindlite.errors import GeoLiteError
from geomindlite.server.events import EventBus

log = logging.getLogger("geomindlite.jobs")

_DEFAULT_BOUND = 1000


@dataclass
class JobHandle:
    """Given to job workers for progress/stage reporting (thread-safe)."""

    job_id: str
    _set: Callable[..., None]

    def set_progress(self, progress: float, stage: str | None = None) -> None:
        self._set(progress=progress, stage=stage)


@dataclass
class Job:
    job_id: str
    kind: str
    status: str = "pending"  # pending|running|succeeded|failed|cancelled
    progress: float = 0.0
    stage: str | None = None
    result: Any = None
    error_code: str | None = None
    correlation_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    task: asyncio.Task[None] | None = field(default=None, repr=False)

    TERMINAL = ("succeeded", "failed", "cancelled")

    @property
    def is_terminal(self) -> bool:
        return self.status in self.TERMINAL

    def public(self, include_result: bool) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "job_id": self.job_id,
            "kind": self.kind,
            "status": self.status,
            "progress": round(self.progress, 4),
            "stage": self.stage,
            "error_code": self.error_code,
            "correlation_id": self.correlation_id,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }
        if include_result and self.is_terminal:
            payload["result"] = self.result
        return payload

    def event(self) -> dict[str, Any]:
        """SSE-safe projection: no result payload, no exception text."""
        return {
            "type": "job",
            "job_id": self.job_id,
            "kind": self.kind,
            "status": self.status,
            "progress": round(self.progress, 4),
            "stage": self.stage,
            "error_code": self.error_code,
        }


class JobRegistry:
    def __init__(self, bus: EventBus, bound: int = _DEFAULT_BOUND) -> None:
        self._bus = bus
        self._bound = bound
        self._jobs: OrderedDict[str, Job] = OrderedDict()
        self._lock = threading.Lock()

    # -- submission -------------------------------------------------------

    def submit(
        self, kind: str, fn: Callable[[JobHandle], Awaitable[Any]]
    ) -> str:
        job = Job(job_id=uuid.uuid4().hex[:16], kind=kind)
        with self._lock:
            self._evict_locked()
            self._jobs[job.job_id] = job

        async def runner() -> None:
            await self._run(job, fn)

        job.task = asyncio.get_running_loop().create_task(runner())
        self._publish(job)
        return job.job_id

    async def _run(self, job: Job, fn: Callable[[JobHandle], Awaitable[Any]]) -> None:
        handle = JobHandle(
            job.job_id,
            lambda **fields: self._update(job, **fields),
        )
        self._update(job, status="running")
        try:
            result = await fn(handle)
        except asyncio.CancelledError:
            self._update(job, status="cancelled")
            raise
        except GeoLiteError as exc:
            log.info("job %s failed: %s [cid=%s]", job.job_id, exc.message, job.correlation_id)
            self._update(job, status="failed", error_code=exc.code)
        except Exception as exc:  # noqa: BLE001 — stable code to clients (G/S redaction)
            log.error(
                "job %s crashed [cid=%s]", job.job_id, job.correlation_id,
                exc_info=exc,
            )
            self._update(job, status="failed", error_code="job_failed")
        else:
            self._update(job, status="succeeded", progress=1.0, result=result)

    # -- state ------------------------------------------------------------

    def _update(self, job: Job, **fields: Any) -> None:
        with self._lock:
            for key, value in fields.items():
                setattr(job, key, value)
            job.updated_at = time.time()
        self._publish(job)

    def _publish(self, job: Job) -> None:
        self._bus.publish(job.event())

    def _evict_locked(self) -> None:
        """Evict at most ONE oldest terminal job (keeps registry ≤ bound
        after the pending insert; running jobs are never evicted)."""
        for job_id, job in self._jobs.items():
            if job.is_terminal:
                del self._jobs[job_id]
                return

    # -- queries ----------------------------------------------------------

    def get(self, job_id: str, *, include_result: bool = True) -> dict[str, Any] | None:
        with self._lock:
            job = self._jobs.get(job_id)
        return job.public(include_result) if job else None

    def snapshot(self) -> list[dict[str, Any]]:
        with self._lock:
            jobs = list(self._jobs.values())
        return [job.public(include_result=False) for job in jobs]

    async def shutdown(self, timeout: float = 5.0) -> None:
        """Cancel running jobs at app shutdown (best-effort)."""
        with self._lock:
            tasks = [j.task for j in self._jobs.values() if j.task and not j.is_terminal]
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
