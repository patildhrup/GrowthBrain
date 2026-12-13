from __future__ import annotations

from fastapi import APIRouter

from app.api.deps import CurrentUser
from app.schemas.common import MarketingStartRequest, StartWorkflowResponse
from app.services.workflows import start_marketing

router = APIRouter(prefix="/marketing", tags=["marketing"])


@router.post("/start", response_model=StartWorkflowResponse)
async def marketing_start(payload: MarketingStartRequest, user: CurrentUser) -> StartWorkflowResponse:
    workflow = await start_marketing(user.id, payload)
    return StartWorkflowResponse(
        workflow_id=workflow.id,
        status=workflow.status,
        kind=workflow.kind,
        stream_url=f"/api/workflows/{workflow.id}/stream",
    )
