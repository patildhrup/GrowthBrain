from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import desc, func, select

from app.core.config import settings
from app.core.errors import NotFoundError
from app.core.utils import truncate, utcnow
from app.database.base import SessionLocal
from app.database.models import (
    AgentOutput,
    AnalyticsRecord,
    Approval,
    BrandProfile,
    Campaign,
    ContentDraft,
    LongTermMemory,
    Publication,
    ResearchHistory,
    ResearchReport,
    ResearchSource,
    Task,
    WorkflowEvent,
    WorkflowRun,
)
from app.memory.long_term import long_term_memory
from app.schemas.common import (
    AgentOutputOut,
    AnalyticsOut,
    ApprovalOut,
    CampaignOut,
    DraftOut,
    MarketingStartRequest,
    PublicationOut,
    ResearchReportOut,
    ResearchStartRequest,
    TaskOut,
    WorkflowBundle,
    WorkflowDetail,
    WorkflowEventOut,
    WorkflowSummary,
)
from app.services.approval import draft_to_dict
from app.services.settings_service import settings_service
from app.workflows.runtime import runtime

logger = logging.getLogger(__name__)


def _workflow_summary(workflow: WorkflowRun) -> WorkflowSummary:
    return WorkflowSummary.model_validate(workflow)


async def _tasks_for(workflow_id: str) -> list[Task]:
    async with SessionLocal() as session:
        return list(
            (
                await session.execute(
                    select(Task)
                    .where(Task.workflow_id == workflow_id)
                    .order_by(Task.created_at)
                )
            ).scalars().all()
        )


async def workflow_detail(workflow_id: str) -> WorkflowDetail:
    async with SessionLocal() as session:
        workflow = await session.get(WorkflowRun, workflow_id)
        if workflow is None:
            raise NotFoundError(f"Workflow '{workflow_id}' not found")
    tasks = await _tasks_for(workflow_id)
    payload = WorkflowSummary.model_validate(workflow).model_dump()
    payload.update(
        {
            "input_payload": workflow.input_payload or {},
            "tasks": [TaskOut.model_validate(task) for task in tasks],
            "meta": workflow.meta or {},
        }
    )
    return WorkflowDetail(**payload)


async def _approval_for(workflow_id: str) -> Approval | None:
    async with SessionLocal() as session:
        return (
            await session.execute(
                select(Approval)
                .where(Approval.workflow_id == workflow_id)
                .order_by(desc(Approval.requested_at))
            )
        ).scalars().first()


async def workflow_bundle(workflow_id: str) -> WorkflowBundle:
    detail = await workflow_detail(workflow_id)
    async with SessionLocal() as session:
        events = list(
            (
                await session.execute(
                    select(WorkflowEvent)
                    .where(WorkflowEvent.workflow_id == workflow_id)
                    .order_by(WorkflowEvent.id)
                    .limit(500)
                )
            ).scalars().all()
        )
        drafts = list(
            (
                await session.execute(
                    select(ContentDraft)
                    .where(
                        ContentDraft.workflow_id == workflow_id,
                        ContentDraft.status != "superseded",
                    )
                    .order_by(desc(ContentDraft.revision), ContentDraft.created_at)
                )
            ).scalars().all()
        )
        approval = await _approval_for(workflow_id)
        report = (
            await session.execute(
                select(ResearchReport).where(ResearchReport.workflow_id == workflow_id)
            )
        ).scalars().first()
        analytics = list(
            (
                await session.execute(
                    select(AnalyticsRecord)
                    .where(AnalyticsRecord.workflow_id == workflow_id)
                    .order_by(AnalyticsRecord.collected_at)
                )
            ).scalars().all()
        )
        publications = list(
            (
                await session.execute(
                    select(Publication)
                    .where(Publication.workflow_id == workflow_id)
                    .order_by(Publication.published_at)
                )
            ).scalars().all()
        )
        outputs = list(
            (
                await session.execute(
                    select(AgentOutput)
                    .where(AgentOutput.workflow_id == workflow_id)
                    .order_by(AgentOutput.created_at)
                    .limit(60)
                )
            ).scalars().all()
        )
        campaign = (
            await session.execute(
                select(Campaign).where(Campaign.workflow_id == workflow_id)
            )
        ).scalars().first()

    return WorkflowBundle(
        workflow=detail,
        events=[WorkflowEventOut.model_validate(event) for event in events],
        drafts=[DraftOut.model_validate(draft) for draft in drafts],
        approval=ApprovalOut.model_validate(approval) if approval else None,
        report=ResearchReportOut.model_validate(report) if report else None,
        analytics=[AnalyticsOut.model_validate(item) for item in analytics],
        publications=[PublicationOut.model_validate(item) for item in publications],
        outputs=[AgentOutputOut.model_validate(item) for item in outputs],
        campaign=CampaignOut.model_validate(campaign) if campaign else None,
    )


async def start_marketing(user_id: str, payload: MarketingStartRequest) -> WorkflowRun:
    await settings_service.resolve_llm(user_id)  # fail early if the provider is unusable
    brief = payload.model_dump()
    brand_profile_id = payload.brand_profile_id
    async with SessionLocal() as session:
        profile = None
        if brand_profile_id:
            profile = await session.get(BrandProfile, brand_profile_id)
        if profile is None:
            profile = BrandProfile(
                user_id=user_id,
                name=payload.campaign_name or payload.product_name,
                product_name=payload.product_name,
                product_description=payload.product_description,
                target_audience=payload.target_audience,
                brand_voice=payload.brand_voice,
                website=payload.website,
                meta={"source": "marketing_start"},
            )
            session.add(profile)
            await session.flush()
        brand_profile_id = profile.id
        workflow = WorkflowRun(
            user_id=user_id,
            kind="marketing",
            status="pending",
            title=payload.campaign_name
            or f"{payload.product_name} — {truncate(payload.objective, 80)}",
            goal=payload.objective,
            input_payload=brief,
            max_iterations=payload.max_iterations or settings.max_marketing_iterations,
            meta={
                "brand_profile_id": brand_profile_id,
                "platforms": payload.platforms,
                "schedule_posts": payload.schedule_posts,
            },
        )
        session.add(workflow)
        await session.flush()
        workflow_id = workflow.id
        session.add(
            Campaign(
                user_id=user_id,
                workflow_id=workflow_id,
                brand_profile_id=brand_profile_id,
                name=payload.campaign_name or payload.product_name,
                objective=payload.objective,
                platforms=payload.platforms,
                status="planning",
            )
        )
        await session.commit()
        await session.refresh(workflow)

    await long_term_memory.store_brand_facts(
        user_id=user_id,
        brand_profile_id=brand_profile_id,
        brand_voice=payload.brand_voice,
        target_audience=payload.target_audience,
        product_name=payload.product_name,
        product_description=payload.product_description,
    )
    initial_state: dict[str, Any] = {
        "workflow_id": workflow_id,
        "user_id": user_id,
        "kind": "marketing",
        "title": workflow.title,
        "goal": payload.objective,
        "brief": {**brief, "brand_profile_id": brand_profile_id},
        "current_task_key": None,
        "results": [],
        "iteration": 0,
        "max_iterations": workflow.max_iterations,
        "max_tasks": settings.max_marketing_tasks,
        "revisions": 0,
        "status": "pending",
        "publications": [],
        "analytics_done": False,
        "next_action": "execute",
        "error": None,
    }
    await runtime.launch(workflow_id, "marketing", initial_state)
    return workflow


async def start_research(user_id: str, payload: ResearchStartRequest) -> WorkflowRun:
    await settings_service.resolve_llm(user_id)
    async with SessionLocal() as session:
        workflow = WorkflowRun(
            user_id=user_id,
            kind="research",
            status="pending",
            title=f"Research: {truncate(payload.query, 120)}",
            goal=payload.query,
            input_payload=payload.model_dump(),
            max_iterations=payload.max_iterations or settings.max_research_iterations,
            meta={
                "depth": payload.depth,
                "focus_areas": payload.focus_areas,
            },
        )
        session.add(workflow)
        await session.flush()
        workflow_id = workflow.id
        session.add(
            ResearchHistory(
                workflow_id=workflow_id,
                user_id=user_id,
                query=payload.query,
                depth=payload.depth,
                status="running",
            )
        )
        await session.commit()
        await session.refresh(workflow)

    initial_state: dict[str, Any] = {
        "workflow_id": workflow_id,
        "user_id": user_id,
        "kind": "research",
        "title": workflow.title,
        "goal": payload.query,
        "brief": {
            "query": payload.query,
            "depth": payload.depth,
            "focus_areas": payload.focus_areas,
        },
        "query": payload.query,
        "depth": payload.depth,
        "focus_areas": payload.focus_areas,
        "current_task_key": None,
        "results": [],
        "iteration": 0,
        "max_iterations": workflow.max_iterations,
        "max_tasks": settings.max_research_tasks,
        "status": "pending",
        "next_action": "execute",
        "error": None,
    }
    await runtime.launch(workflow_id, "research", initial_state)
    return workflow


async def list_workflows(
    *,
    kind: str | None = None,
    status: str | None = None,
    limit: int = 30,
    offset: int = 0,
    user_id: str | None = None,
) -> tuple[list[WorkflowSummary], int]:
    async with SessionLocal() as session:
        stmt = select(WorkflowRun)
        count_stmt = select(func.count(WorkflowRun.id))
        if kind:
            stmt = stmt.where(WorkflowRun.kind == kind)
            count_stmt = count_stmt.where(WorkflowRun.kind == kind)
        if status:
            stmt = stmt.where(WorkflowRun.status == status)
            count_stmt = count_stmt.where(WorkflowRun.status == status)
        if user_id:
            stmt = stmt.where(WorkflowRun.user_id == user_id)
            count_stmt = count_stmt.where(WorkflowRun.user_id == user_id)
        rows = (
            await session.execute(
                stmt.order_by(desc(WorkflowRun.created_at)).limit(limit).offset(offset)
            )
        ).scalars().all()
        total = int((await session.execute(count_stmt)).scalar_one() or 0)
    return [_workflow_summary(row) for row in rows], total


async def campaigns(user_id: str | None = None) -> list[CampaignOut]:
    async with SessionLocal() as session:
        stmt = select(Campaign)
        if user_id:
            stmt = stmt.where(Campaign.user_id == user_id)
        rows = (
            await session.execute(stmt.order_by(desc(Campaign.created_at)).limit(100))
        ).scalars().all()
    return [CampaignOut.model_validate(row) for row in rows]


async def research_history(user_id: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
    async with SessionLocal() as session:
        stmt = select(ResearchHistory)
        if user_id:
            stmt = stmt.where(ResearchHistory.user_id == user_id)
        rows = (
            await session.execute(stmt.order_by(desc(ResearchHistory.created_at)).limit(limit))
        ).scalars().all()
        payload = []
        for row in rows:
            report = (
                await session.execute(
                    select(ResearchReport).where(ResearchReport.workflow_id == row.workflow_id)
                )
            ).scalars().first()
            payload.append(
                {
                    "id": row.id,
                    "workflow_id": row.workflow_id,
                    "query": row.query,
                    "depth": row.depth,
                    "status": row.status,
                    "summary": row.summary,
                    "source_count": row.source_count,
                    "created_at": row.created_at,
                    "completed_at": row.completed_at,
                    "report_id": report.id if report else None,
                    "title": report.title if report else None,
                }
            )
        return payload


async def dashboard_stats(user_id: str | None = None) -> dict[str, Any]:
    async with SessionLocal() as session:
        base = [] if user_id is None else [WorkflowRun.user_id == user_id]

        async def count(model, *conditions) -> int:
            stmt = select(func.count(model.id))
            for condition in [*(base if model is WorkflowRun else []), *conditions]:
                stmt = stmt.where(condition)
            return int((await session.execute(stmt)).scalar_one() or 0)

        workflows_total = await count(WorkflowRun)
        marketing_total = await count(WorkflowRun, WorkflowRun.kind == "marketing")
        research_total = await count(WorkflowRun, WorkflowRun.kind == "research")
        running = await count(WorkflowRun, WorkflowRun.status == "running")
        awaiting = await count(WorkflowRun, WorkflowRun.status == "awaiting_approval")
        completed = await count(WorkflowRun, WorkflowRun.status == "completed")
        failed = await count(WorkflowRun, WorkflowRun.status == "failed")
        blocked = await count(WorkflowRun, WorkflowRun.status.in_(["blocked", "approval_expired"]))

        approval_stmt = select(func.count(Approval.id)).where(Approval.status == "pending")
        pending_approvals = int((await session.execute(approval_stmt)).scalar_one() or 0)
        published_stmt = select(func.count(Publication.id)).where(
            Publication.status == "published"
        )
        publications = int((await session.execute(published_stmt)).scalar_one() or 0)
        scheduled = int(
            (
                await session.execute(
                    select(func.count(Publication.id)).where(Publication.status == "scheduled")
                )
            ).scalar_one()
            or 0
        )
        drafts = int(
            (
                await session.execute(
                    select(func.count(ContentDraft.id)).where(
                        ContentDraft.status != "superseded"
                    )
                )
            ).scalar_one()
            or 0
        )
        sources = int(
            (
                await session.execute(select(func.count(ResearchSource.id)))
            ).scalar_one()
            or 0
        )
        mock_sources = int(
            (
                await session.execute(
                    select(func.count(ResearchSource.id)).where(ResearchSource.is_mock.is_(True))
                )
            ).scalar_one()
            or 0
        )
        memory_total = int(
            (
                await session.execute(
                    select(func.count(LongTermMemory.id)).where(
                        *([LongTermMemory.user_id == user_id] if user_id else [])
                    )
                )
            ).scalar_one()
            or 0
        )
        recent = (
            await session.execute(
                select(WorkflowRun)
                .where(*base)
                .order_by(desc(WorkflowRun.created_at))
                .limit(8)
            )
        ).scalars().all()
        status_rows = (
            await session.execute(
                select(WorkflowRun.status, func.count(WorkflowRun.id))
                .where(*base)
                .group_by(WorkflowRun.status)
            )
        ).all()
        recent_events = (
            await session.execute(
                select(WorkflowEvent).order_by(desc(WorkflowEvent.id)).limit(12)
            )
        ).scalars().all()

    return {
        "workflows": {
            "total": workflows_total,
            "marketing": marketing_total,
            "research": research_total,
            "running": running,
            "awaiting_approval": awaiting,
            "completed": completed,
            "failed": failed,
            "blocked": blocked,
        },
        "approvals": {"pending": pending_approvals},
        "content": {
            "drafts": drafts,
            "published": publications,
            "scheduled": scheduled,
            "sources": sources,
            "mock_sources": mock_sources,
            "memory_items": memory_total,
        },
        "status_breakdown": [{"status": status, "count": int(total)} for status, total in status_rows],
        "recent_workflows": [_workflow_summary(row).model_dump() for row in recent],
        "recent_events": [
            {
                "id": event.id,
                "workflow_id": event.workflow_id,
                "type": event.type,
                "agent": event.agent,
                "message": event.message,
                "created_at": event.created_at,
            }
            for event in recent_events
        ],
        "runtime": settings_service.runtime_info(),
        "generated_at": utcnow().isoformat(),
    }


async def research_report_for(workflow_id: str) -> ResearchReportOut:
    async with SessionLocal() as session:
        report = (
            await session.execute(
                select(ResearchReport).where(ResearchReport.workflow_id == workflow_id)
            )
        ).scalars().first()
        if report is None:
            raise NotFoundError("No report exists for this workflow yet")
    return ResearchReportOut.model_validate(report)


async def approval_detail(approval_id: str) -> dict[str, Any]:
    from app.services.approval import approval_service

    return await approval_service.get_detail(approval_id)
