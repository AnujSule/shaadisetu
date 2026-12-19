"""In-process event-scoped WebSocket hub for live multi-organizer collaboration updates."""

import asyncio
from collections import defaultdict
from datetime import datetime, timezone
import threading
from typing import Any, Optional

from fastapi import WebSocket


class EventBroadcaster:
    """Broadcasts lightweight change notifications to organizers viewing the same event."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._subscribers: dict[
            str, set[tuple[asyncio.AbstractEventLoop, WebSocket, Optional[str]]]
        ] = defaultdict(set)

    def register(
        self, event_id: str, websocket: WebSocket, *, user_id: Optional[str] = None
    ) -> asyncio.AbstractEventLoop:
        loop = asyncio.get_running_loop()
        with self._lock:
            self._subscribers[event_id].add((loop, websocket, user_id))
        return loop

    def unregister(self, event_id: str, websocket: WebSocket) -> None:
        with self._lock:
            subs = self._subscribers.get(event_id)
            if not subs:
                return
            to_drop = {triple for triple in subs if triple[1] is websocket}
            subs.difference_update(to_drop)
            if not subs:
                self._subscribers.pop(event_id, None)

    def disconnect_user_from_event(
        self, event_id: str, user_id: str, *, code: int = 4403
    ) -> None:
        """Immediately close any open WebSocket for ``user_id`` on ``event_id``."""
        with self._lock:
            subs = self._subscribers.get(event_id)
            if not subs:
                return
            targets = [triple for triple in subs if triple[2] == user_id]
            subs.difference_update(targets)
            if not subs:
                self._subscribers.pop(event_id, None)
        for loop, ws, _uid in targets:
            if not loop.is_closed():
                try:
                    asyncio.run_coroutine_threadsafe(self._safe_close(ws, code), loop)
                except RuntimeError:
                    pass

    def disconnect_user(self, user_id: str, *, code: int = 4401) -> None:
        """Immediately close all open WebSockets belonging to ``user_id`` (e.g., on logout)."""
        with self._lock:
            event_ids = list(self._subscribers.keys())
        for event_id in event_ids:
            self.disconnect_user_from_event(event_id, user_id, code=code)

    def publish_sync(
        self,
        event_id: str,
        *,
        change_type: str,
        actor: str = "system",
        actor_user_id: Optional[str] = None,
        details: Optional[dict[str, Any]] = None,
    ) -> None:
        """Schedule a JSON notification onto each subscriber's event loop."""
        with self._lock:
            targets = list(self._subscribers.get(event_id, ()))
        if not targets:
            return
        payload = {
            "type": change_type,
            "event_id": event_id,
            "actor": actor,
            "actor_user_id": actor_user_id,
            "details": details or {},
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        for loop, ws, _uid in targets:
            if loop.is_closed():
                self.unregister(event_id, ws)
                continue
            try:
                asyncio.run_coroutine_threadsafe(
                    self._safe_send(event_id, ws, payload), loop
                )
            except RuntimeError:
                self.unregister(event_id, ws)

    async def _safe_send(
        self, event_id: str, websocket: WebSocket, payload: dict[str, Any]
    ) -> None:
        try:
            await websocket.send_json(payload)
        except Exception:
            self.unregister(event_id, websocket)

    @staticmethod
    async def _safe_close(websocket: WebSocket, code: int) -> None:
        try:
            await websocket.close(code=code)
        except Exception:
            pass


broadcaster = EventBroadcaster()
