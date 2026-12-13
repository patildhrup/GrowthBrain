from __future__ import annotations

import logging
from typing import Any

from app.agents.base import AgentContext, AgentResult
from app.core.utils import truncate
from app.database.base import SessionLocal
from app.database.models import AnalyticsRecord
from app.memory.long_term import long_term_memory
from app.schemas.agents import AnalyticsOutput

logger = logging.getLogger(__name__)

SYSTEM = """You are GrowthBrain's Analytics and Feedback agent.
You interpret campaign performance and turn it into the next iteration's decisions.

Rules:
- Never present synthetic/mock metrics as observed performance. If the data is mock, say so first.
- Distinguish statistical noise from actionable signal; state sample-size caveats.
- Tie every recommendation to a specific metric movement or qualitative signal.
- Return JSON matching the requested schema exactly."""


async def run_analyst(ctx: AgentContext) -> AgentResult:
    platforms = ctx.platforms
    try:
        tool = await ctx.tool("analytics_retrieve", {"platforms": platforms, "window_days": 7})
        payload = tool.data
        tool_mock = tool.is_mock
    except Exception as exc:
        payload = {"is_mock": True, "error": str(exc), "metrics": []}
        tool_mock = True
        await ctx.emit(
            "agent.progress",
            message=f"Analytics retrieval failed: {str(exc)[:240]}. Continuing with a labelled gap.",
        )

    context = {
        "brief": ctx.brief,
        "platforms": platforms,
        "analytics": payload,
        "publications": ctx.extra.get("publications") or [],
        "memory": ctx.memory_brief(),
        "workflow_id": ctx.workflow_id,
    }
    result = await ctx.llm.structured(
        AnalyticsOutput,
        system=SYSTEM,
        user=(
            f"Interpret this week's campaign performance for {ctx.brief.get('product_name')}. "
            f"Objective: {ctx.brief.get('objective')}. Platforms: {', '.join(platforms)}. "
            "Make the mock/live provenance explicit and recommend the next experiment."
        ),
        context=context,
        agent=ctx.agent,
    )
    output: AnalyticsOutput = result.data  # type: ignore[assignment]
    is_mock = bool(payload.get("is_mock")) or result.is_mock or output.confidence == "mock"

    created = []
    async with SessionLocal() as session:
        for metric in output.platform_metrics:
            record = AnalyticsRecord(
                workflow_id=ctx.workflow_id,
                campaign_id=ctx.extra.get("campaign_id"),
                platform=metric.platform,
                metrics=metric.model_dump(mode="json"),
                insights=output.insights,
                is_mock=is_mock,
                meta={
                    "summary": output.summary,
                    "next_actions": output.next_actions,
                    "confidence": "mock" if is_mock else output.confidence,
                    "provider": result.provider,
                    "model": result.model,
                },
            )
            session.add(record)
            created.append(record)
        await session.commit()
        for record in created:
            await session.refresh(record)

    await long_term_memory.store(
        user_id=ctx.user_id,
        namespace="marketing",
        kind="campaign_learning",
        key=f"campaign_learning:{ctx.workflow_id}",
        content=(
            f"Campaign {ctx.brief.get('campaign_name') or ctx.brief.get('product_name')}: "
            f"{truncate(output.summary, 1200)} Insights: {'; '.join(output.insights[:4])}. "
            f"Next actions: {'; '.join(output.next_actions[:4])}."
        ),
        brand_profile_id=ctx.extra.get("brand_profile_id"),
        meta={"workflow_id": ctx.workflow_id, "is_mock": is_mock},
    )

    lines = [
        "# Analytics and feedback",
        "",
        f"> {'**MOCK / SYNTHETIC DATA** — not observed performance.' if is_mock else 'Observed performance data.'}",
        "",
        output.summary,
        "",
        "## Platform metrics",
        "",
        "| Platform | Impressions | Engagements | Clicks | Conversions | Eng. rate |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for metric in output.platform_metrics:
        lines.append(
            f"| {metric.platform} | {metric.impressions} | {metric.engagements} | "
            f"{metric.clicks} | {metric.conversions} | {metric.engagement_rate}% |"
        )
    lines += ["", "## Insights"] + [f"- {item}" for item in output.insights]
    lines += ["", "## Next actions"] + [f"- {item}" for item in output.next_actions]
    await ctx.emit(
        "analytics.ready",
        message=(
            f"Analytics collected for {len(output.platform_metrics)} platform(s)"
            + (" [MOCK]" if is_mock else "")
        ),
        data={
            "is_mock": is_mock,
            "summary": output.summary[:700],
            "metrics": [metric.model_dump(mode="json") for metric in output.platform_metrics],
        },
    )
    return AgentResult(
        summary=truncate(output.summary, 1200),
        content="\n".join(lines),
        structured=output.model_dump(mode="json"),
        meta={
            "is_mock": is_mock,
            "provider": result.provider,
            "model": result.model,
            "latency_ms": result.latency_ms,
        },
        state_updates={"analytics_done": True},
    )
