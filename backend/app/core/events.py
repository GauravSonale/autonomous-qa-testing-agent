"""Real-time WebSocket connection manager and event broadcasting hub."""

import asyncio
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any
from fastapi import WebSocket

from app.core.logging import logger


class ExecutionEventManager:
    """Manages active WebSocket subscribers per execution_id and global feed."""

    def __init__(self) -> None:
        self._execution_subscribers: dict[int, set[WebSocket]] = defaultdict(set)
        self._global_subscribers: set[WebSocket] = set()
        self._lock = asyncio.Lock()

    async def connect_execution(self, execution_id: int, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self._execution_subscribers[execution_id].add(websocket)

    async def connect_global(self, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self._global_subscribers.add(websocket)

    async def disconnect(self, websocket: WebSocket, execution_id: int | None = None) -> None:
        async with self._lock:
            self._global_subscribers.discard(websocket)
            if execution_id is not None:
                self._execution_subscribers[execution_id].discard(websocket)
            else:
                for subs in self._execution_subscribers.values():
                    subs.discard(websocket)

    async def broadcast_execution_event(
        self, execution_id: int, event_type: str, payload: dict[str, Any]
    ) -> None:
        message = {
            "execution_id": execution_id,
            "event": event_type,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "data": payload,
        }
        async with self._lock:
            targets = list(self._execution_subscribers.get(execution_id, set())) + list(
                self._global_subscribers
            )
        stale: list[WebSocket] = []
        for ws in targets:
            try:
                await ws.send_json(message)
            except Exception as exc:
                logger.debug("Removing closed WebSocket client: %s", exc)
                stale.append(ws)
        if stale:
            async with self._lock:
                for ws in stale:
                    self._global_subscribers.discard(ws)
                    self._execution_subscribers[execution_id].discard(ws)


event_manager = ExecutionEventManager()
