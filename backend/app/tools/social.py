from __future__ import annotations

import logging
import random
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy import select

from app.core.config import settings
from app.core.errors import ToolExecutionError
from app.core.utils import canonicalize_url, utcnow
from app.database.base import SessionLocal
from app.database.models import AnalyticsRecord, ContentDraft
from app.services.publishing import publishing_service
from app.tools.base import ToolContext, ToolDefinition, ToolRegistry, ToolResult
from app.tools.permissions import ANALYST_ONLY, PUBLISHER_ONLY, RESEARCH_AGENTS

logger = logging.getLogger(__name__)


# ------------------------------------------------------------------ publishing
class PublishInput(BaseModel):
    approval_id: str = Field(min_length=8, max_length=64)
    draft_id: str = Field(min_length=8, max_length=64)
    scheduled_for: datetime | None = Field(
        default=None, description="ISO timestamp; omit to publish immediately"
    )


async def _publish(args: BaseModel, ctx: ToolContext) -> ToolResult:
    payload = args  # type: PublishInput
    if not ctx.workflow_id:
        raise ToolExecutionError("Publishing requires a workflow context")
    result = await publishing_service.publish_draft(
        workflow_id=ctx.workflow_id,
        approval_id=payload.approval_id,
        draft_id=payload.draft_id,
        scheduled_for=payload.scheduled_for,
        actor=ctx.actor,
    )
    is_mock = result["mode"] == "mock"
    return ToolResult(
        data=result,
        preview=(
            f"{result['platform']}: {result['status']} via {result['adapter']} ({result['mode']})"
        ),
        is_mock=is_mock,
        meta={"approval_id": payload.approval_id},
    )


# ------------------------------------------------------------------- analytics
class AnalyticsInput(BaseModel):
    platforms: list[str] = Field(default_factory=list)
    window_days: int = Field(default=7, ge=1, le=90)


async def _analytics(args: BaseModel, ctx: ToolContext) -> ToolResult:
    payload = args  # type: AnalyticsInput
    if not ctx.workflow_id:
        raise ToolExecutionError("Analytics retrieval requires a workflow context")
    async with SessionLocal() as session:
        drafts = (
            await session.execute(
                select(ContentDraft).where(ContentDraft.workflow_id == ctx.workflow_id)
            )
        ).scalars().all()
        stored = (
            await session.execute(
                select(AnalyticsRecord).where(AnalyticsRecord.workflow_id == ctx.workflow_id)
            )
        ).scalars().all()
    platforms = payload.platforms or sorted({draft.platform for draft in drafts}) or ["linkedin"]
    if stored:
        return ToolResult(
            data={
                "is_mock": any(record.is_mock for record in stored),
                "records": [
                    {
                        "platform": record.platform,
                        "metrics": record.metrics,
                        "insights": record.insights,
                        "collected_at": record.collected_at.isoformat(),
                        "is_mock": record.is_mock,
                    }
                    for record in stored
                ],
            },
            preview=f"{len(stored)} stored analytics record(s)",
            is_mock=any(record.is_mock for record in stored),
        )

    # There is no paid analytics API configured. Return a clearly labelled
    # synthetic dataset rather than pretending these are observed metrics.
    rng = random.Random(int(utcnow().strftime("%Y%m%d")) + len(ctx.workflow_id))
    metrics = []
    for platform in platforms:
        impressions = rng.randint(3200, 22000)
        engagements = int(impressions * rng.uniform(0.032, 0.078))
        clicks = int(engagements * rng.uniform(0.12, 0.3))
        conversions = int(clicks * rng.uniform(0.04, 0.12))
        metrics.append(
            {
                "platform": platform,
                "impressions": impressions,
                "engagements": engagements,
                "clicks": clicks,
                "conversions": conversions,
                "engagement_rate": round(engagements / impressions * 100, 2),
            }
        )
    return ToolResult(
        data={
            "is_mock": True,
            "provider": "growthbrain-mock-analytics",
            "note": (
                "No platform analytics credentials are configured. These numbers are synthetic "
                "and must not be reported as observed performance."
            ),
            "window_days": payload.window_days,
            "metrics": metrics,
        },
        preview=f"Synthetic analytics for {len(platforms)} platform(s) [MOCK]",
        is_mock=True,
    )


def register_publishing_tools(registry: ToolRegistry) -> None:
    registry.register(
        ToolDefinition(
            name="social_publish",
            description=(
                "Publish or schedule ONE approved content draft. The tool independently verifies "
                "the approval record and content hash; it fails closed if approval is missing, "
                "rejected, expired or stale. Only the publisher agent may call it."
            ),
            input_schema=PublishInput,
            executor=_publish,
            permissions=PUBLISHER_ONLY,
            category="publishing",
            sensitive=True,
            timeout_seconds=settings.publish_timeout_seconds + 10,
        )
    )
    registry.register(
        ToolDefinition(
            name="analytics_retrieve",
            description=(
                "Retrieve engagement metrics for the workflow. Returns stored data when available; "
                "otherwise returns a clearly-labelled synthetic dataset."
            ),
            input_schema=AnalyticsInput,
            executor=_analytics,
            permissions=ANALYST_ONLY,
            category="analytics",
            timeout_seconds=30,
        )
    )
