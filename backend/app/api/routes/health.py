from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from sqlalchemy import text

from app.core.config import settings
from app.core.utils import iso_now
from app.database.base import SessionLocal
from app.services.settings_service import settings_service
from app.tools.registry import tool_registry

router = APIRouter(tags=["health"])


@router.get("/health")
async def health() -> dict[str, Any]:
    database_ok = True
    database_error: str | None = None
    try:
        async with SessionLocal() as session:
            await session.execute(text("SELECT 1"))
    except Exception as exc:  # noqa: BLE001 - health endpoint reports, never raises
        database_ok = False
        database_error = str(exc)[:300]
    return {
        "status": "ok" if database_ok else "degraded",
        "app": settings.app_name,
        "version": settings.app_version,
        "environment": settings.environment,
        "time": iso_now(),
        "database": {"ok": database_ok, "error": database_error},
        "runtime": settings_service.runtime_info(),
        "tools": len(tool_registry.all_tools()),
    }


@router.get("/health/providers")
async def provider_health() -> dict[str, Any]:
    """Reports configuration only — never returns secret material."""
    return {
        "llm": {
            "provider": settings.llm_provider,
            "model": settings.resolved_llm_model,
            "configured": settings.provider_key_configured(),
        },
        "providers": settings_service.provider_status(),
        "search": {
            "provider": "mock" if settings.mock_external_apis else settings.search_provider,
            "mock_external_apis": settings.mock_external_apis,
        },
        "publishing": {
            "mode": settings.publishing_mode,
            "facebook_configured": bool(settings.resolved_facebook_page_token),
        },
        "checkpointer": {"backend": settings.checkpoint_backend},
    }
