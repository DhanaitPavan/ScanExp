import asyncio
from collections import defaultdict
from collections.abc import AsyncGenerator
import json
from typing import Any


class ScanEventBroker:
    """In-memory SSE pub/sub broker for single-instance development.

    Replace with Redis Pub/Sub when scaling workers horizontally.
    """

    def __init__(self) -> None:
        self._subscribers: dict[str, set[asyncio.Queue[tuple[str, dict[str, Any]]]]] = defaultdict(set)

    async def publish(self, scan_id: str, event_type: str, payload: dict[str, Any]) -> None:
        queues = list(self._subscribers.get(scan_id, ()))
        for queue in queues:
            await queue.put((event_type, payload))

    async def subscribe(
        self,
        scan_id: str,
        *,
        initial_event: tuple[str, dict[str, Any]] | None = None,
        heartbeat_seconds: float = 15.0,
    ) -> AsyncGenerator[str, None]:
        queue: asyncio.Queue[tuple[str, dict[str, Any]]] = asyncio.Queue()
        self._subscribers[scan_id].add(queue)
        try:
            if initial_event is not None:
                event_type, data = initial_event
                yield _format_sse(event_type, data)
                if event_type in {"done", "error", "needs_input"}:
                    return
            while True:
                try:
                    event_type, data = await asyncio.wait_for(queue.get(), timeout=heartbeat_seconds)
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
                    continue
                yield _format_sse(event_type, data)
                if event_type in {"done", "error", "needs_input"}:
                    return
        finally:
            self._subscribers[scan_id].discard(queue)
            if not self._subscribers[scan_id]:
                self._subscribers.pop(scan_id, None)


def _format_sse(event_type: str, payload: dict[str, Any]) -> str:
    return f"event: {event_type}\ndata: {json.dumps(payload, default=str)}\n\n"


broker = ScanEventBroker()
