from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import select

from app.core.config import settings
from app.core.errors import LLMError
from app.llm.service import LLMConfig, LLMService, resolve_env_config
from app.database.base import SessionLocal
from app.database.models import LlmSetting

logger = logging.getLogger(__name__)


class SettingsService:
    async def resolve_config(self, user_id: str) -> LLMConfig:
        async with SessionLocal() as session:
            row = (
                await session.execute(select(LlmSetting).where(LlmSetting.user_id == user_id))
            ).scalars().first()
        if row is None:
            return resolve_env_config()
        return resolve_env_config(
            provider=row.provider,
            model=row.model,
            base_url=row.base_url,
            temperature=row.temperature,
            max_tokens=row.max_tokens,
        )

    async def resolve_llm(self, user_id: str) -> LLMService:
        return LLMService(await self.resolve_config(user_id))

    async def get_public(self, user_id: str) -> dict[str, Any]:
        async with SessionLocal() as session:
            row = (
                await session.execute(select(LlmSetting).where(LlmSetting.user_id == user_id))
            ).scalars().first()
        if row is None:
            provider = settings.llm_provider
            return {
                "provider": provider,
                "model": settings.resolved_llm_model,
                "base_url": settings.resolved_llm_base_url or None,
                "temperature": settings.llm_temperature,
                "max_tokens": settings.llm_max_tokens,
                "key_configured": settings.provider_key_configured(provider),
                "providers": self.provider_status(),
            }
        return {
            "provider": row.provider,
            "model": row.model,
            "base_url": row.base_url,
            "temperature": row.temperature,
            "max_tokens": row.max_tokens,
            "key_configured": settings.provider_key_configured(row.provider),
            "providers": self.provider_status(),
        }

    def provider_status(self) -> list[dict[str, Any]]:
        return [
            {
                "id": "nvidia",
                "label": "NVIDIA NIM",
                "requires_key": True,
                "key_configured": bool(settings.nvidia_api_key),
                "default_model": settings.nvidia_model,
                "default_base_url": settings.nvidia_base_url,
                "note": "OpenAI-compatible hosted endpoint. Key stays server-side.",
            },
            {
                "id": "ollama",
                "label": "Ollama (local)",
                "requires_key": False,
                "key_configured": True,
                "default_model": settings.ollama_model,
                "default_base_url": settings.ollama_base_url,
                "note": "Local open models via Ollama's OpenAI-compatible API.",
            },
            {
                "id": "mock",
                "label": "Mock (deterministic, offline)",
                "requires_key": False,
                "key_configured": True,
                "default_model": "growthbrain-deterministic-v1",
                "default_base_url": None,
                "note": "No model calls. Every artifact is labelled as mock.",
            },
        ]

    async def update(self, user_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        async with SessionLocal() as session:
            row = (
                await session.execute(select(LlmSetting).where(LlmSetting.user_id == user_id))
            ).scalars().first()
            if row is None:
                row = LlmSetting(user_id=user_id)
                session.add(row)
            provider = payload["provider"]
            row.provider = provider
            row.model = payload["model"]
            if payload.get("base_url"):
                row.base_url = payload["base_url"].rstrip("/")
            elif provider == "nvidia":
                row.base_url = settings.nvidia_base_url
            elif provider == "ollama":
                row.base_url = settings.ollama_base_url
            else:
                row.base_url = None
            row.temperature = payload.get("temperature", settings.llm_temperature)
            row.max_tokens = payload.get("max_tokens", settings.llm_max_tokens)
            await session.commit()
        return await self.get_public(user_id)

    async def test(
        self,
        user_id: str,
        *,
        provider: str | None = None,
        model: str | None = None,
        base_url: str | None = None,
    ) -> dict[str, Any]:
        if provider:
            config = resolve_env_config(
                provider=provider,
                model=model,
                base_url=base_url,
            )
        else:
            config = await self.resolve_config(user_id)
        service = LLMService(config)
        try:
            result = await service.probe()
            return {"ok": True, **result}
        except Exception as exc:  # noqa: BLE001 - surfaced to the settings UI
            logger.warning("LLM test failed: %s", exc)
            return {
                "ok": False,
                "provider": config.provider,
                "model": config.model,
                "latency_ms": 0,
                "error": str(exc)[:600],
            }

    def runtime_info(self) -> dict[str, Any]:
        return {
            "app_name": settings.app_name,
            "version": settings.app_version,
            "environment": settings.environment,
            "search_provider": "mock" if settings.mock_external_apis else settings.search_provider,
            "publishing_mode": settings.publishing_mode,
            "checkpointer": settings.checkpoint_backend,
            "github_configured": bool(settings.github_token),
            "nvidia_configured": bool(settings.nvidia_api_key),
            "tavily_configured": bool(settings.tavily_api_key),
            "firecrawl_configured": bool(settings.firecrawl_api_key),
            "facebook_configured": bool(settings.resolved_facebook_page_token),
            "page_extractor": settings.page_extractor,
            "mock_external_apis": settings.mock_external_apis,
            "approval_ttl_minutes": settings.approval_ttl_minutes,
            "database_backend": settings.database_url.split(":", 1)[0],
            "chroma_enabled": settings.chroma_enabled,
        }


settings_service = SettingsService()
