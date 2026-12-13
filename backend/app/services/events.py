from __future__ import annotations

import asyncio
import logging
from collections import defaultdict
from typing import Any

from app.core.utils import iso_now
from app.database.base import SessionLocal
from app.database.models import WorkflowEvent

logger = logging.getLogger(__name__)


class EventBus:
    """In-process fan-out for SSE subscribers.

    Persistence happens first; the bus only accelerates delivery to connected
    browsers. Reconnecting clients replay missed events from the database, so a
    restart or dropped connection never loses progress history.
    """

    def __init__(self) -> None:
        self._subscribers: dict[str, set[asyncio.Queue]] = defaultdict(set)
        self._lock = asyncio.Lock()

    async def subscribe(self, workflow_id: str) -> asyncio.Queue:
        queue: asyncio.Queue = asyncio.Queue(maxsize=500)
        async with self._lock:
            self._subscribers[workflow_id].add(queue)
        return queue

    async def unsubscribe(self, workflow_id: str, queue: asyncio.Queue) -> None:
        async with self._lock:
            self._subscribers[workflow_id].discard(queue)
            if not self._subscribers[workflow_id]:
                self._subscribers.pop(workflow_id, None)

    def publish(self, workflow_id: str, payload: dict[str, Any]) -> None:
        for queue in list(self._subscribers.get(workflow_id, set())):
            try:
                queue.put_nowait(payload)
            except asyncio.QueueFull:
                try:
                    queue.get_nowait()
                    queue.put_nowait(payload)
                except Exception:  # pragma: no cover
                    pass


class EventService:
    async def emit(
        self,
        workflow_id: str,
        event_type: str,
        *,
        agent: str | None = None,
        task_key: str | None = None,
        message: str | None = None,
        data: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Persist and broadcast a workflow event.

        Uses its own short-lived session so an event is never rolled back with an
        unrelated agent transaction.
        """
        payload_data = data or {}
        event_id: int | None = None
        created = iso_now()
        try:
            async with SessionLocal() as session:
                event = WorkflowEvent(
                    workflow_id=workflow_id,
                    type=event_type,
                    agent=agent,
                    task_key=task_key,
                    message=message,
                    data=payload_data,
                )
                session.add(event)
                await session.commit()
                await session.refresh(event)
                event_id = event.id
                created = event.created_at.isoformat()
        except Exception:  # pragma: no cover - never break the workflow on telemetry
            logger.exception("Failed to persist event %s for %s", event_type, workflow_id)

        payload = {
            "id": event_id or 0,
            "workflow_id": workflow_id,
            "type": event_type,
            "agent": agent,
            "task_key": task_key,
            "message": message,
            "data": payload_data,
            "created_at": created,
        }
        event_bus.publish(workflow_id, payload)
        return payload


event_bus = EventBus()
event_service = EventService()
