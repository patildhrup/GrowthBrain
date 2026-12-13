from __future__ import annotations

import asyncio
import logging

from app.core.config import settings
from app.services.approval import approval_service
from app.services.publishing import publishing_service

logger = logging.getLogger(__name__)


class MaintenanceService:
    """Background loops that make time-based guarantees real.

    * Expire pending approvals so publishing is blocked by policy, not UI state.
    * Publish due scheduled posts, re-verifying approval at execution time.
    """

    def __init__(self) -> None:
        self._tasks: list[asyncio.Task] = []
        self._stop = asyncio.Event()

    async def start(self) -> None:
        if self._tasks:
            return
        self._stop.clear()
        self._tasks = [
            asyncio.create_task(self._loop("approval-sweeper", self._sweep_approvals), name="approval-sweeper"),
            asyncio.create_task(self._loop("scheduled-publisher", self._publish_scheduled), name="scheduled-publisher"),
        ]
        logger.info("Maintenance loops started")

    async def stop(self) -> None:
        self._stop.set()
        for task in self._tasks:
            task.cancel()
        for task in self._tasks:
            try:
                await task
            except (asyncio.CancelledError, Exception):  # noqa: BLE001
                pass
        self._tasks.clear()
        logger.info("Maintenance loops stopped")

    async def _loop(self, name: str, func) -> None:
        while not self._stop.is_set():
            try:
                await func()
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001 - loop must survive individual failures
                logger.exception("Maintenance task %s failed", name)
            try:
                await asyncio.wait_for(
                    self._stop.wait(), timeout=max(5, settings.approval_sweep_seconds)
                )
            except asyncio.TimeoutError:
                continue

    async def _sweep_approvals(self) -> None:
        expired = await approval_service.expire_due()
        if expired:
            logger.info("Expired %d approval request(s)", len(expired))

    async def _publish_scheduled(self) -> None:
        published = await publishing_service.publish_scheduled_due()
        if published:
            logger.info("Published %d scheduled post(s)", len(published))


maintenance = MaintenanceService()
