from __future__ import annotations

import asyncio
import json
from typing import Any

from fastapi import APIRouter, Header, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import select

from app.api.deps import CurrentUser
from app.core.errors import NotFoundError, WorkflowConflictError
from app.core.utils import utcnow
from app.database.base import SessionLocal
from app.database.models import WorkflowEvent, WorkflowRun
from app.schemas.common import (
    PaginatedWorkflows,
    WorkflowBundle,
    WorkflowDetail,
    WorkflowEventOut,
)
from app.services.events import event_bus
from app.services.workflows import list_workflows, workflow_bundle, workflow_detail
from app.workflows.runtime import runtime

router = APIRouter(tags=["workflows"])


async def _workflow_or_404(workflow_id: str) -> WorkflowRun:
    async with SessionLocal() as session:
        workflow = await session.get(WorkflowRun, workflow_id)
        if workflow is None:
            raise NotFoundError(f"Workflow '{workflow_id}' not found")
        return workflow


@router.get("/workflows", response_model=PaginatedWorkflows)
async def get_workflows(
    user: CurrentUser,
    kind: str | None = Query(default=None, pattern="^(marketing|research)$"),
    status: str | None = None,
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> PaginatedWorkflows:
    items, total = await list_workflows(
        kind=kind, status=status, limit=limit, offset=offset, user_id=user.id
    )
    return PaginatedWorkflows(items=items, total=total)


@router.get("/workflows/{workflow_id}", response_model=WorkflowDetail)
async def get_workflow(workflow_id: str, user: CurrentUser) -> WorkflowDetail:
    return await workflow_detail(workflow_id)


@router.get("/workflows/{workflow_id}/bundle", response_model=WorkflowBundle)
async def get_bundle(workflow_id: str, user: CurrentUser) -> WorkflowBundle:
    return await workflow_bundle(workflow_id)


@router.get("/workflows/{workflow_id}/events", response_model=list[WorkflowEventOut])
async def get_events(
    workflow_id: str,
    user: CurrentUser,
    after_id: int = Query(default=0, ge=0),
    limit: int = Query(default=500, ge=1, le=2000),
) -> list[WorkflowEventOut]:
    async with SessionLocal() as session:
        rows = (
            await session.execute(
                select(WorkflowEvent)
                .where(
                    WorkflowEvent.workflow_id == workflow_id,
                    WorkflowEvent.id > after_id,
                )
                .order_by(WorkflowEvent.id)
                .limit(limit)
            )
        ).scalars().all()
    return [WorkflowEventOut.model_validate(row) for row in rows]


def _sse(event: dict[str, Any]) -> str:
    payload = json.dumps(
        {
            "id": event.get("id"),
            "workflow_id": event.get("workflow_id"),
            "type": event.get("type"),
            "agent": event.get("agent"),
            "task_key": event.get("task_key"),
            "message": event.get("message"),
            "data": event.get("data") or {},
            "created_at": event.get("created_at"),
        },
        default=str,
    )
    return f"id: {event.get('id')}\ndata: {payload}\n\n"


@router.get("/workflows/{workflow_id}/stream")
async def stream_workflow(
    workflow_id: str,
    request: Request,
    user: CurrentUser,
    last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
    after_id: int = Query(default=0, ge=0),
) -> StreamingResponse:
    """Real SSE stream backed by persisted events plus in-process fan-out.

    Reconnecting clients replay anything they missed using the standard
    ``Last-Event-ID`` header (or ``after_id``), so progress is never lost.
    """
    await _workflow_or_404(workflow_id)
    cursor = max(after_id, int(last_event_id or 0) if str(last_event_id or "0").isdigit() else 0)

    async def generator():
        nonlocal cursor
        yield "retry: 2000\n\n"
        async with SessionLocal() as session:
            replay = (
                await session.execute(
                    select(WorkflowEvent)
                    .where(
                        WorkflowEvent.workflow_id == workflow_id,
                        WorkflowEvent.id > cursor,
                    )
                    .order_by(WorkflowEvent.id)
                    .limit(1000)
                )
            ).scalars().all()
        for event in replay:
            cursor = max(cursor, event.id)
            yield _sse(
                {
                    "id": event.id,
                    "workflow_id": event.workflow_id,
                    "type": event.type,
                    "agent": event.agent,
                    "task_key": event.task_key,
                    "message": event.message,
                    "data": event.data or {},
                    "created_at": event.created_at.isoformat() if event.created_at else None,
                }
            )
        queue = await event_bus.subscribe(workflow_id)
        try:
            while True:
                if await request.is_disconnected():
                    break
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=15)
                except asyncio.TimeoutError:
                    yield ": ping\n\n"
                    continue
                if int(event.get("id") or 0) and int(event.get("id") or 0) <= cursor:
                    continue
                cursor = max(cursor, int(event.get("id") or 0))
                yield _sse(event)
        finally:
            await event_bus.unsubscribe(workflow_id, queue)

    return StreamingResponse(
        generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )


@router.post("/workflows/{workflow_id}/cancel")
async def cancel_workflow(workflow_id: str, user: CurrentUser) -> dict[str, Any]:
    workflow = await _workflow_or_404(workflow_id)
    if workflow.status in ("completed", "failed", "blocked", "approval_expired", "cancelled"):
        raise WorkflowConflictError(f"Workflow is already '{workflow.status}'")
    cancelled = await runtime.cancel(workflow_id)
    async with SessionLocal() as session:
        row = await session.get(WorkflowRun, workflow_id)
        if row:
            row.status = "cancelled"
            row.current_task = "Cancelled by user"
            row.completed_at = utcnow()
            row.updated_at = utcnow()
            await session.commit()
    return {"workflow_id": workflow_id, "status": "cancelled", "task_cancelled": cancelled}
