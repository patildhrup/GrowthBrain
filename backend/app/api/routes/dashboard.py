from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser
from app.services.settings_service import settings_service
from app.services.workflows import dashboard_stats

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("")
async def get_dashboard(user: CurrentUser) -> dict[str, Any]:
    return await dashboard_stats(user.id)


@router.get("/runtime")
async def runtime_status() -> dict[str, Any]:
    return settings_service.runtime_info()
