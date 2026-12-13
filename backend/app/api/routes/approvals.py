from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query
from sqlalchemy import select

from app.api.deps import CurrentUser
from app.database.base import SessionLocal
from app.database.models import WorkflowRun
from app.schemas.common import ApprovalDecisionRequest, ApprovalResolvedResponse
from app.services.approval import approval_service
from app.services.workflows import approval_detail
from app.workflows.runtime import runtime

router = APIRouter(prefix="/approvals", tags=["approvals"])


@router.get("")
async def list_approvals(
    user: CurrentUser,
    status: str | None = Query(default=None, pattern="^(pending|approved|rejected|expired)$"),
    limit: int = Query(default=50, ge=1, le=200),
) -> list[dict[str, Any]]:
    return await approval_service.list_approvals(
        status=status, limit=limit, user_id=user.id
    )


@router.get("/{approval_id}")
async def get_approval(approval_id: str, user: CurrentUser) -> dict[str, Any]:
    return await approval_detail(approval_id)


@router.post("/{approval_id}/decision", response_model=ApprovalResolvedResponse)
async def decide_approval(
    approval_id: str,
    payload: ApprovalDecisionRequest,
    user: CurrentUser,
) -> ApprovalResolvedResponse:
    approval = await approval_service.decide(
        approval_id,
        payload.decision,
        reason=payload.reason,
        decided_by=payload.decided_by or user.name,
    )
    async with SessionLocal() as session:
        workflow = await session.get(WorkflowRun, approval["workflow_id"])
        kind = workflow.kind if workflow else "marketing"
    # The API decides in the database first, then resumes the real LangGraph
    # interrupt. The publisher re-verifies approval before writing anything.
    await runtime.resume(approval["workflow_id"], kind, {"decision": payload.decision})
    return ApprovalResolvedResponse(
        approval_id=approval_id,
        status=approval["status"],
        workflow_id=approval["workflow_id"],
        published=False,
    )
