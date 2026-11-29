"""SSE event bus (gateway-core spec).

Job events carry ONLY id/status/progress/error_code — never result
payloads or exception text (S-010 redaction). Publishing is thread-safe
(worker threads schedule onto the loop). Subscribers are isolated: a dead
or slow consumer can't disrupt the publisher or other subscribers.
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import AsyncIterator

log = logging.getLogger("geomindlite.events")

_HEARTBEAT_SECONDS = 15.0
_QUEUE_BOUND = 64


class EventBus:
    def __init__(self) -> None:
        self._subscribers: set[asyncio.Queue[dict]] = set()
        self._loop: asyncio.AbstractEventLoop | None = None

    # -- lifecycle --------------------------------------------------------

    def attach_loop(self) -> None:
        """Capture the running loop (called once at app startup)."""
        self._loop = asyncio.get_running_loop()

    # -- publishing -------------------------------------------------------

    def publish(self, event: dict) -> None:
        """Broadcast an event to all subscribers, from any thread."""
        loop = self._loop
        if loop is None or loop.is_closed():
            return
        for queue in list(self._subscribers):

            def _deliver(q: asyncio.Queue[dict] = queue, e: dict = event) -> None:
                if q.full():
                    try:
                        q.get_nowait()  # drop oldest for slow consumers
                    except asyncio.QueueEmpty:
                        return
                q.put_nowait(e)

            try:
                loop.call_soon_threadsafe(_deliver)
            except RuntimeError:  # loop shutting down
                return

    # -- subscribing ------------------------------------------------------

    def subscribe(self) -> asyncio.Queue[dict]:
        queue: asyncio.Queue[dict] = asyncio.Queue(maxsize=_QUEUE_BOUND)
        self._subscribers.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue[dict]) -> None:
        self._subscribers.discard(queue)

    async def stream(self, queue: asyncio.Queue[dict]) -> AsyncIterator[str]:
        """Yield SSE frames from a queue; heartbeats keep proxies alive."""
        try:
            while True:
                try:
                    event = await asyncio.wait_for(
                        queue.get(), timeout=_HEARTBEAT_SECONDS
                    )
                except TimeoutError:
                    yield ": heartbeat\n\n"
                    continue
                yield f"data: {json.dumps(event, separators=(',', ':'))}\n\n"
        finally:
            self.unsubscribe(queue)
