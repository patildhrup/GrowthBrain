from __future__ import annotations

import asyncio
import contextlib
import logging
import os
from pathlib import Path
from typing import Any

import aiosqlite
from langgraph.checkpoint.memory import MemorySaver
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.types import Command
from sqlalchemy import select

from app.core.config import BACKEND_DIR, settings
from app.core.utils import utcnow
from app.database.base import SessionLocal
from app.database.models import WorkflowRun
from app.graphs.builder import build_marketing_graph, build_research_graph
from app.services.events import event_service

logger = logging.getLogger(__name__)

# ------------------------------------------------------------------ JsonPlusSerializer shim
# langgraph-checkpoint-sqlite serializes checkpoint state with
# ``langgraph.checkpoint.serde.jsonplus.JsonPlusSerializer``. Incompatible
# langchain/langgraph version combinations ship a serializer without
# ``dumps``/``loads``, crashing checkpoint persistence with
# ``'JsonPlusSerializer' object has no attribute 'dumps'``. Add the missing
# methods defensively so checkpoint save/resume works even in mixed environments.
try:  # pragma: no cover - defensive shim for optional third-party package
    from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer

    _serializer = JsonPlusSerializer()

    if not hasattr(_serializer, "dumps"):
        import json as _json

        def _dumps(self, obj):  # type: ignore[no-redef]
            return _json.dumps(obj)

        JsonPlusSerializer.dumps = _dumps  # type: ignore[attr-defined]

    if not hasattr(_serializer, "loads"):
        import json as _json

        def _loads(self, data):  # type: ignore[no-redef]
            return _json.loads(data)

        JsonPlusSerializer.loads = _loads  # type: ignore[attr-defined]
except ImportError:
    pass


class WorkflowRuntime:
    """Owns graph compilation, checkpoint lifecycle and background execution."""

    def __init__(self) -> None:
        self.checkpointer: Any = None
        self._sqlite_conn: aiosqlite.Connection | None = None
        self._exit_stack: contextlib.AsyncExitStack | None = None
        self.graphs: dict[str, Any] = {}
        self._tasks: dict[str, asyncio.Task] = {}
        self._locks: dict[str, asyncio.Lock] = {}
        self._started = False

    # ------------------------------------------------------------------ setup
    async def startup(self) -> None:
        if self._started:
            return
        backend = settings.checkpoint_backend
        if backend == "sqlite":
            raw = settings.checkpoint_db_path
            path = Path(raw)
            if not path.is_absolute():
                path = BACKEND_DIR / path
            path.parent.mkdir(parents=True, exist_ok=True)
            self._sqlite_conn = await aiosqlite.connect(str(path))
            self.checkpointer = AsyncSqliteSaver(self._sqlite_conn)
            await self.checkpointer.setup()
            logger.info("LangGraph checkpointer: sqlite (%s)", path)
        elif backend == "postgres":
            if not settings.checkpoint_database_url:
                raise RuntimeError(
                    "CHECKPOINT_BACKEND=postgres requires CHECKPOINT_DATABASE_URL"
                )
            from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

            self._exit_stack = contextlib.AsyncExitStack()
            self.checkpointer = await self._exit_stack.enter_async_context(
                AsyncPostgresSaver.from_conn_string(settings.checkpoint_database_url)
            )
            await self.checkpointer.setup()
            logger.info("LangGraph checkpointer: postgres")
        else:
            self.checkpointer = MemorySaver()
            logger.warning("LangGraph checkpointer: in-memory (not durable across restarts)")

        self.graphs = {
            "marketing": build_marketing_graph(self.checkpointer),
            "research": build_research_graph(self.checkpointer),
        }
        self._started = True
        await self.recover_incomplete()

    async def shutdown(self) -> None:
        for workflow_id, task in list(self._tasks.items()):
            if not task.done():
                task.cancel()
        self._tasks.clear()
        if self._exit_stack is not None:
            await self._exit_stack.aclose()
            self._exit_stack = None
        if self._sqlite_conn is not None:
            await self._sqlite_conn.close()
            self._sqlite_conn = None
        self._started = False

    # ----------------------------------------------------------------- config
    @staticmethod
    def _config(workflow_id: str) -> dict[str, Any]:
        return {"configurable": {"thread_id": workflow_id}, "recursion_limit": 120}

    def _graph(self, kind: str) -> Any:
        graph = self.graphs.get(kind)
        if graph is None:
            raise RuntimeError(f"No graph compiled for kind '{kind}'")
        return graph

    def _lock(self, workflow_id: str) -> asyncio.Lock:
        lock = self._locks.get(workflow_id)
        if lock is None:
            lock = asyncio.Lock()
            self._locks[workflow_id] = lock
        return lock

    def _track(self, workflow_id: str, task: asyncio.Task) -> None:
        self._tasks[workflow_id] = task

        def _done(finished: asyncio.Task) -> None:
            # Only clear the registry entry if it still points at this task;
            # a later resume may already own the slot.
            if self._tasks.get(workflow_id) is finished:
                self._tasks.pop(workflow_id, None)

        task.add_done_callback(_done)

    # ----------------------------------------------------------------- launch
    async def launch(self, workflow_id: str, kind: str, initial_state: dict[str, Any]) -> None:
        if not self._started:
            await self.startup()
        graph = self._graph(kind)
        task = asyncio.create_task(
            self._run(workflow_id, kind, graph, initial_state),
            name=f"workflow:{workflow_id}",
        )
        self._track(workflow_id, task)
        logger.info("Launched %s workflow %s", kind, workflow_id)

    async def resume(self, workflow_id: str, kind: str, payload: dict[str, Any]) -> None:
        """Resume a paused graph after a human decision.

        Runs are serialised per workflow by an asyncio lock. A resume that is
        requested while an agent step is still finishing therefore waits for
        the checkpoint to become interruptible instead of injecting its value
        into a later, unrelated interrupt.
        """
        if not self._started:
            await self.startup()
        graph = self._graph(kind)
        task = asyncio.create_task(
            self._run(
                workflow_id,
                kind,
                graph,
                Command(resume=payload),
                require_interrupt=True,
            ),
            name=f"workflow-resume:{workflow_id}",
        )
        self._track(workflow_id, task)
        logger.info("Resume queued for workflow %s", workflow_id)

    async def cancel(self, workflow_id: str) -> bool:
        task = self._tasks.get(workflow_id)
        if task and not task.done():
            task.cancel()
            return True
        return False

    async def _run(
        self,
        workflow_id: str,
        kind: str,
        graph: Any,
        graph_input: Any,
        *,
        require_interrupt: bool = False,
    ) -> None:
        async with self._lock(workflow_id):
            if require_interrupt:
                snapshot = await graph.aget_state(self._config(workflow_id))
                if not snapshot or not snapshot.next:
                    logger.warning(
                        "Skipping resume for %s: graph is not paused at an interrupt",
                        workflow_id,
                    )
                    return
            try:
                result = await graph.ainvoke(graph_input, config=self._config(workflow_id))
                interrupts = (
                    (result or {}).get("__interrupt__") if isinstance(result, dict) else None
                )
                if interrupts:
                    logger.info("Workflow %s paused at approval gate", workflow_id)
                    return
                # If a graph ended without finalizing, make that visible rather than
                # leaving the workflow stuck as "running".
                async with SessionLocal() as session:
                    workflow = await session.get(WorkflowRun, workflow_id)
                    if workflow and workflow.status in ("pending", "running"):
                        workflow.status = "failed"
                        workflow.error = workflow.error or "Graph ended without a final state."
                        workflow.updated_at = utcnow()
                        await session.commit()
            except asyncio.CancelledError:
                await event_service.emit(
                    workflow_id,
                    "workflow.cancelled",
                    agent=None,
                    message="Workflow execution was cancelled.",
                )
                raise
            except Exception as exc:  # noqa: BLE001 - persisted for the UI
                logger.exception("Workflow %s failed", workflow_id)
                message = str(exc)[:4000]
                async with SessionLocal() as session:
                    workflow = await session.get(WorkflowRun, workflow_id)
                    if workflow:
                        workflow.status = "failed"
                        workflow.error = message
                        workflow.completed_at = utcnow()
                        workflow.updated_at = utcnow()
                        await session.commit()
                await event_service.emit(
                    workflow_id,
                    "workflow.failed",
                    agent=None,
                    message=f"Workflow failed: {message[:300]}",
                    data={"error": message},
                )

    # --------------------------------------------------------------- recovery
    async def recover_incomplete(self) -> None:
        """Best-effort recovery for workflows interrupted by a server restart.

        Approval-paused workflows are left untouched (a human decision resumes
        them). Other running workflows are re-invoked from their last checkpoint.
        """
        async with SessionLocal() as session:
            rows = (
                await session.execute(
                    select(WorkflowRun).where(
                        WorkflowRun.status.in_(["pending", "running"]),
                    )
                )
            ).scalars().all()
            candidates = [(row.id, row.kind, row.status) for row in rows]
        for workflow_id, kind, status in candidates:
            if workflow_id in self._tasks:
                continue
            graph = self.graphs.get(kind)
            if graph is None:
                continue
            try:
                snapshot = await graph.aget_state(self._config(workflow_id))
                if not snapshot or not snapshot.next:
                    continue
                logger.info("Recovering workflow %s from checkpoint", workflow_id)
                task = asyncio.create_task(
                    self._run(workflow_id, kind, graph, None),
                    name=f"workflow-recover:{workflow_id}",
                )
                self._track(workflow_id, task)
            except Exception:
                logger.exception("Could not recover workflow %s", workflow_id)


runtime = WorkflowRuntime()
