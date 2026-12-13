from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query
from sqlalchemy import desc, select

from app.agents.registry import agent_catalog
from app.api.deps import CurrentUser
from app.core.config import settings
from app.database.base import SessionLocal
from app.database.models import ToolExecution
from app.schemas.settings import LlmSettingsOut, LlmSettingsUpdate, LlmTestRequest, LlmTestResponse
from app.services.settings_service import settings_service
from app.tools.registry import tool_registry

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("/llm", response_model=LlmSettingsOut)
async def get_llm_settings(user: CurrentUser) -> LlmSettingsOut:
    return LlmSettingsOut(**await settings_service.get_public(user.id))


@router.put("/llm", response_model=LlmSettingsOut)
async def update_llm_settings(user: CurrentUser, payload: LlmSettingsUpdate) -> LlmSettingsOut:
    return LlmSettingsOut(
        **await settings_service.update(user.id, payload.model_dump())
    )


@router.post("/llm/test", response_model=LlmTestResponse)
async def test_llm(user: CurrentUser, payload: LlmTestRequest) -> LlmTestResponse:
    result = await settings_service.test(
        user.id,
        provider=payload.provider,
        model=payload.model,
        base_url=payload.base_url,
    )
    return LlmTestResponse(**result)


@router.get("/agents")
async def get_agents() -> dict[str, Any]:
    return {"agents": agent_catalog()}


@router.get("/tools")
async def get_tools(user: CurrentUser) -> dict[str, Any]:
    tools = tool_registry.describe()
    async with SessionLocal() as session:
        rows = (
            await session.execute(
                select(ToolExecution).order_by(desc(ToolExecution.id)).limit(50)
            )
        ).scalars().all()
    return {
        "tools": tools,
        "recent_executions": [
            {
                "id": row.id,
                "workflow_id": row.workflow_id,
                "agent": row.agent,
                "tool_name": row.tool_name,
                "status": row.status,
                "is_mock": row.is_mock,
                "latency_ms": row.latency_ms,
                "result_preview": row.result_preview,
                "error": row.error,
                "created_at": row.created_at,
            }
            for row in rows
        ],
        "policy": {
            "permissions_enforced_in_backend": True,
            "copywriter_can_publish": False,
            "publisher_requires_approval": True,
            "mock_external_apis": settings.mock_external_apis,
            "publishing_mode": settings.publishing_mode,
        },
    }


@router.get("/runtime")
async def get_runtime() -> dict[str, Any]:
    return settings_service.runtime_info()
