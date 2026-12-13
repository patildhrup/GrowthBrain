from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser
from app.schemas.common import ResearchReportOut, ResearchStartRequest, StartWorkflowResponse
from app.services.workflows import research_history, research_report_for, start_research

router = APIRouter(prefix="/research", tags=["research"])


@router.post("/start", response_model=StartWorkflowResponse)
async def research_start(payload: ResearchStartRequest, user: CurrentUser) -> StartWorkflowResponse:
    workflow = await start_research(user.id, payload)
    return StartWorkflowResponse(
        workflow_id=workflow.id,
        status=workflow.status,
        kind=workflow.kind,
        stream_url=f"/api/workflows/{workflow.id}/stream",
    )


@router.get("/history")
async def get_history(
    user: CurrentUser,
    limit: int = Query(default=50, ge=1, le=200),
) -> list[dict[str, Any]]:
    return await research_history(user.id, limit)


@router.get("/reports/{workflow_id}", response_model=ResearchReportOut)
async def get_report(workflow_id: str, user: CurrentUser) -> ResearchReportOut:
    return await research_report_for(workflow_id)
