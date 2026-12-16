from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime
from typing import Any

from langgraph.types import interrupt
from sqlalchemy import desc, select

from app.agents.base import AgentContext
from app.agents.registry import agent_label, agent_spec, is_known_agent
from app.core.config import settings
from app.core.errors import LLMError
from app.core.utils import as_utc, slugify, truncate, utcnow
from app.database.base import SessionLocal
from app.database.models import (
    AgentOutput,
    AnalyticsRecord,
    Approval,
    Campaign,
    ContentDraft,
    Publication,
    ResearchHistory,
    ResearchReport,
    Task,
    WorkflowRun,
)
from app.graphs.state import WorkflowState
from app.memory.long_term import long_term_memory
from app.memory.research_cache import research_cache
from app.schemas.agents import PlannerReviewOutput, ResearchReviewOutput
from app.services.approval import approval_service
from app.services.events import event_service
from app.services.settings_service import settings_service
from app.tools.permissions import RESEARCH_AGENTS

logger = logging.getLogger(__name__)


# --------------------------------------------------------------------- helpers
def task_to_dict(task: Task) -> dict[str, Any]:
    return {
        "id": task.id,
        "key": task.key,
        "title": task.title,
        "description": task.description,
        "agent": task.agent,
        "status": task.status,
        "priority": task.priority,
        "iteration": task.iteration,
        "result_ref": task.result_ref,
        "summary": task.summary,
        "error": task.error,
        "created_at": task.created_at.isoformat() if task.created_at else None,
        "completed_at": task.completed_at.isoformat() if task.completed_at else None,
    }


async def load_tasks(workflow_id: str) -> list[dict[str, Any]]:
    async with SessionLocal() as session:
        rows = (
            await session.execute(
                select(Task)
                .where(Task.workflow_id == workflow_id)
                .order_by(Task.priority, Task.created_at)
            )
        ).scalars().all()
    return [task_to_dict(row) for row in rows]


def _fallback_agent(kind: str, text: str) -> str:
    lowered = (text or "").lower()
    if kind == "marketing":
        if any(word in lowered for word in ("publish", "distribut", "schedule")):
            return "publisher"
        if any(word in lowered for word in ("analytic", "metric", "feedback", "performance")):
            return "analyst"
        if any(word in lowered for word in ("copy", "draft", "write", "content")):
            return "copywriter"
        if any(word in lowered for word in ("strateg", "position", "calendar", "pillar")):
            return "strategist"
        return "trend_watcher"
    if any(word in lowered for word in ("github", "open source", "oss", "repository", "ecosystem")):
        return "research.ecosystem"
    if any(word in lowered for word in ("framework", "technical", "architecture", "technology")):
        return "research.framework"
    if any(word in lowered for word in ("partner", "integration", "channel")):
        return "research.partner"
    if any(word in lowered for word in ("synth", "report", "executive", "recommend")):
        return "research.synthesizer"
    return "research.competitor"


def _normalise_planned(
    kind: str,
    planned: list[dict[str, Any]],
    *,
    existing_keys: set[str] | None = None,
    exclude_agents: set[str] | None = None,
    limit: int = 16,
) -> list[dict[str, Any]]:
    existing_keys = set(existing_keys or set())
    output: list[dict[str, Any]] = []
    for index, item in enumerate(planned):
        title = str(item.get("title") or "Untitled task").strip()
        description = str(item.get("description") or title).strip()
        agent = str(item.get("agent") or "").strip()
        if not is_known_agent(kind, agent):
            agent = _fallback_agent(kind, f"{title} {description} {agent}")
        if exclude_agents and agent in exclude_agents:
            continue
        key = slugify(str(item.get("key") or title), 60).replace("-", "_")
        if not key:
            key = f"task_{index + 1}"
        candidate = key
        suffix = 2
        while candidate in existing_keys:
            candidate = f"{key}_{suffix}"
            suffix += 1
        existing_keys.add(candidate)
        output.append(
            {
                "key": candidate,
                "title": title[:500],
                "description": description[:4000],
                "agent": agent,
                "priority": max(1, min(10, int(item.get("priority") or 5))),
                "rationale": str(item.get("rationale") or ""),
            }
        )
        if len(output) >= limit:
            break
    return output


async def add_tasks(
    workflow_id: str,
    planned: list[dict[str, Any]],
    *,
    kind: str,
    iteration: int,
    max_tasks: int,
    exclude_agents: set[str] | None = None,
) -> list[dict[str, Any]]:
    if not planned:
        return []
    async with SessionLocal() as session:
        existing = (
            await session.execute(select(Task).where(Task.workflow_id == workflow_id))
        ).scalars().all()
        existing_keys = {task.key for task in existing}
        active = [task for task in existing if task.status in ("pending", "running")]
        room = max(0, max_tasks - len(existing))
        normalised = _normalise_planned(
            kind,
            planned,
            existing_keys=existing_keys,
            exclude_agents=exclude_agents,
            limit=min(room, len(planned)),
        )
        created: list[Task] = []
        for item in normalised:
            task = Task(
                workflow_id=workflow_id,
                key=item["key"],
                title=item["title"],
                description=item["description"],
                agent=item["agent"],
                priority=item["priority"],
                iteration=iteration,
                status="pending",
                meta={"rationale": item.get("rationale", "")},
            )
            session.add(task)
            created.append(task)
        await session.commit()
        for task in created:
            await session.refresh(task)
        payload = [task_to_dict(task) for task in created]
        if created:
            await event_service.emit(
                workflow_id,
                "plan.updated",
                agent="planner",
                message=f"Planner added {len(created)} task(s): "
                + ", ".join(task.title for task in created[:3]),
                data={"tasks": [{"key": item["key"], "title": item["title"], "agent": item["agent"]} for item in payload]},
            )
        return payload


async def ensure_task(
    state: WorkflowState,
    *,
    key: str,
    agent: str,
    title: str,
    description: str,
    priority: int = 2,
) -> list[dict[str, Any]]:
    workflow_id = state["workflow_id"]
    async with SessionLocal() as session:
        rows = (
            await session.execute(select(Task).where(Task.workflow_id == workflow_id))
        ).scalars().all()
        if any(row.key == key for row in rows):
            return []
        if any(row.agent == agent and row.status in ("pending", "running") for row in rows):
            return []
        if any(row.agent == agent and row.status == "completed" for row in rows) and key in (
            "publish_approved",
            "collect_analytics",
            "synthesize_report",
        ):
            return []
    return await add_tasks(
        workflow_id,
        [{"key": key, "agent": agent, "title": title, "description": description, "priority": priority}],
        kind=state["kind"],
        iteration=int(state.get("iteration") or 0),
        max_tasks=int(state.get("max_tasks") or 12),
    )


async def cancel_tasks(workflow_id: str, keys: list[str]) -> None:
    if not keys:
        return
    async with SessionLocal() as session:
        rows = (
            await session.execute(
                select(Task).where(Task.workflow_id == workflow_id, Task.key.in_(keys))
            )
        ).scalars().all()
        for row in rows:
            if row.status in ("pending", "running"):
                row.status = "cancelled"
        await session.commit()


async def _load_drafts(workflow_id: str) -> list[ContentDraft]:
    async with SessionLocal() as session:
        return list(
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


async def _load_publications(workflow_id: str) -> list[Publication]:
    async with SessionLocal() as session:
        return list(
            (
                await session.execute(
                    select(Publication).where(Publication.workflow_id == workflow_id)
                )
            ).scalars().all()
        )


async def _load_approval(workflow_id: str) -> Approval | None:
    async with SessionLocal() as session:
        return (
            await session.execute(
                select(Approval)
                .where(Approval.workflow_id == workflow_id)
                .order_by(desc(Approval.requested_at))
            )
        ).scalars().first()


def _approval_status(approval: Approval | None) -> str:
    if approval is None:
        return ""
    if approval.status == "pending" and as_utc(approval.expires_at) <= utcnow():
        return "expired"
    return approval.status


async def _load_findings(workflow_id: str) -> list[dict[str, Any]]:
    async with SessionLocal() as session:
        outputs = (
            await session.execute(
                select(AgentOutput)
                .where(AgentOutput.workflow_id == workflow_id)
                .order_by(AgentOutput.created_at)
            )
        ).scalars().all()
    findings: list[dict[str, Any]] = []
    for output in outputs:
        structured = (output.meta or {}).get("structured") or {}
        for item in structured.get("key_findings") or []:
            if not isinstance(item, dict):
                continue
            findings.append(
                {
                    "claim": truncate(str(item.get("claim") or ""), 300),
                    "detail": truncate(str(item.get("detail") or ""), 900),
                    "source_urls": list(item.get("source_urls") or [])[:4],
                    "confidence": item.get("confidence") or "inferred",
                    "category": item.get("category") or output.agent,
                }
            )
    return findings


def _memory_query(state: WorkflowState) -> str:
    brief = state.get("brief") or {}
    return " ".join(
        str(part)
        for part in (
            brief.get("product_name"),
            brief.get("objective"),
            brief.get("target_audience"),
            state.get("query"),
            brief.get("query"),
        )
        if part
    )


async def _memory(state: WorkflowState) -> list[dict[str, Any]]:
    try:
        return await long_term_memory.retrieve(
            user_id=state["user_id"],
            query=_memory_query(state),
            top_k=settings.memory_top_k,
        )
    except Exception:  # memory is an optimisation, never a hard dependency
        logger.exception("Long-term memory retrieval failed")
        return []


async def _update_workflow(workflow_id: str, **values: Any) -> None:
    async with SessionLocal() as session:
        workflow = await session.get(WorkflowRun, workflow_id)
        if workflow is None:
            return
        for key, value in values.items():
            setattr(workflow, key, value)
        workflow.updated_at = utcnow()
        await session.commit()


# ---------------------------------------------------------------------- planner
def _deterministic_plan(kind: str, state: dict[str, Any]) -> Any:
    """Rule-based plan fallback used only when the LLM returns unusable output.

    Keeps the workflow moving instead of failing on the first agent step.
    Labelled so reviewers can see its origin. Still passes through the same
    approval gate (marketing) or research synthesis.
    """
    from app.schemas.agents import PlanOutput, PlannedTask, ResearchPlanOutput

    if kind == "marketing":
        brief = state.get("brief") or {}
        product = str(brief.get("product_name") or "the product")
        objective = str(brief.get("objective") or "increase qualified demand")
        audience = str(brief.get("target_audience") or "the target buyer")
        platforms = list(brief.get("platforms") or ["linkedin"])
        tasks = [
            PlannedTask(
                key="competitor_scan",
                agent="trend_watcher",
                title="Scan competitors and category trends",
                description=f"Research competitors and market trends for {product} targeting {audience}.",
                priority=2,
            ),
            PlannedTask(
                key="market_strategy",
                agent="strategist",
                title="Build positioning and content calendar",
                description=f"Derive strategy and calendar for {product}: {objective}.",
                priority=3,
            ),
            PlannedTask(
                key="content_drafts",
                agent="copywriter",
                title="Write platform-native drafts",
                description=f"Draft posts for {', '.join(platforms)} based on the approved strategy.",
                priority=4,
            ),
        ]
        return PlanOutput(
            reasoning="DETERMINISTIC FALLBACK: LLM planner output could not be validated; using a rule-based plan.",
            tasks=tasks,
            assumptions=[
                "No model-generated plan was available; tasks are derived from the campaign brief.",
            ],
        )
    else:
        query = str(state.get("query") or "research question")
        tasks = [
            PlannedTask(
                key="competitor_landscape",
                agent="research.competitor",
                title="Map the competitor landscape",
                description=f"Research competitors and market context for: {query}",
                priority=2,
            ),
            PlannedTask(
                key="oss_ecosystem_scan",
                agent="research.ecosystem",
                title="Scan the open-source ecosystem",
                description="Survey open-source projects, repos, and adoption signals.",
                priority=3,
            ),
            PlannedTask(
                key="framework_comparison",
                agent="research.framework",
                title="Compare relevant frameworks and technologies",
                description="Compare technical options and trade-offs.",
                priority=4,
            ),
            PlannedTask(
                key="partner_landscape",
                agent="research.partner",
                title="Identify partnership candidates",
                description="Find potential partners and integration opportunities.",
                priority=5,
            ),
        ]
        return ResearchPlanOutput(
            reasoning="DETERMINISTIC FALLBACK: LLM planner output could not be validated; using a rule-based plan.",
            tasks=tasks,
            coverage_goals=["verified facts", "source diversity"],
            assumptions=[
                "No model-generated plan was available; tasks are derived from the research question.",
            ],
        )


async def planner_node(state: WorkflowState) -> dict[str, Any]:
    workflow_id = state["workflow_id"]
    kind = state["kind"]
    await _update_workflow(
        workflow_id,
        status="running",
        current_agent="planner",
        current_task="Building the execution plan",
        started_at=utcnow(),
        error=None,
    )
    await event_service.emit(
        workflow_id,
        "workflow.started",
        agent="planner",
        message=f"{kind.title()} workflow started",
        data={"kind": kind, "title": state.get("title")},
    )
    memory = await _memory(state)

    llm = await settings_service.resolve_llm(state["user_id"])
    if kind == "marketing":
        from app.schemas.agents import PlanOutput

        brief = state.get("brief") or {}
        context = {
            "brief": brief,
            "memory": memory,
            "platforms": brief.get("platforms"),
            "duration_days": brief.get("duration_days"),
        }
        try:
            result = await llm.structured(
                PlanOutput,
                system=(
                    "You are GrowthBrain's Planner/Orchestrator for a marketing workflow. "
                    "Produce the smallest plan that reaches a reviewable, platform-native content set. "
                    "Required: evidence scan, strategy, copywriting. Publishing and analytics happen only "
                    "after a human approval gate that you cannot bypass. Agents available: "
                    "trend_watcher, strategist, copywriter, publisher, analyst. Return JSON."
                ),
                user=(
                    f"Goal: {brief.get('objective')}\nProduct: {brief.get('product_name')}\n"
                    f"Audience: {brief.get('target_audience')}\nBrand voice: {brief.get('brand_voice')}\n"
                    f"Platforms: {', '.join(brief.get('platforms') or [])}\n"
                    f"Campaign duration: {brief.get('duration_days')} days\n"
                    "Plan research, strategy and compliant platform-native drafts. Do not plan publishing "
                    "before human approval."
                ),
                context=context,
                agent="planner",
            )
            planned = [task.model_dump() for task in result.data.tasks]  # type: ignore[attr-defined]
            coverage_goals: list[str] = []
            reasoning = result.data.reasoning  # type: ignore[attr-defined]
            assumptions = result.data.assumptions  # type: ignore[attr-defined]
        except LLMError as exc:
            result = _deterministic_plan(kind, state)
            planned = [task.model_dump() for task in result.tasks]
            coverage_goals = []
            reasoning = result.reasoning
            assumptions = result.assumptions
    else:
        from app.schemas.agents import ResearchPlanOutput

        try:
            result = await llm.structured(
                ResearchPlanOutput,
                system=(
                    "You are GrowthBrain's Research Planner. Decompose an executive research question "
                    "into independent, non-overlapping evidence tasks. Agents: research.competitor, "
                    "research.ecosystem, research.framework, research.partner. Synthesis is a later step, "
                    "so do not plan it. Return JSON."
                ),
                user=(
                    f"Research question: {state.get('query')}\nDepth: {state.get('depth')}\n"
                    f"Focus areas: {', '.join(state.get('focus_areas') or []) or 'not specified'}\n"
                    "Plan evidence collection that separates verified facts from inference."
                ),
                context={
                    "query": state.get("query"),
                    "depth": state.get("depth"),
                    "focus_areas": state.get("focus_areas"),
                    "memory": memory,
                },
                agent="research.planner",
            )
            planned = [task.model_dump() for task in result.data.tasks]  # type: ignore[attr-defined]
            coverage_goals = list(result.data.coverage_goals)  # type: ignore[attr-defined]
            reasoning = result.data.reasoning  # type: ignore[attr-defined]
            assumptions = result.data.assumptions  # type: ignore[attr-defined]
        except LLMError as exc:
            result = _deterministic_plan(kind, state)
            planned = [task.model_dump() for task in result.tasks]
            coverage_goals = list(result.coverage_goals)
            reasoning = result.reasoning
            assumptions = result.assumptions

    max_tasks = int(state.get("max_tasks") or (12 if kind == "marketing" else 14))
    exclude_agents = {"publisher"} if kind == "marketing" else None
    normalised = _normalise_planned(
        kind,
        planned,
        exclude_agents=exclude_agents,
        limit=max_tasks,
    )
    created = await add_tasks(
        workflow_id,
        normalised,
        kind=kind,
        iteration=0,
        max_tasks=max_tasks,
        exclude_agents=exclude_agents,
    )
    tasks = await load_tasks(workflow_id)
    await event_service.emit(
        workflow_id,
        "plan.created",
        agent="planner",
        message=f"Plan ready — {len(created)} task(s)",
        data={
            "reasoning": reasoning,
            "assumptions": assumptions,
            "coverage_goals": coverage_goals,
            "tasks": [
                {
                    "key": task["key"],
                    "title": task["title"],
                    "agent": task["agent"],
                    "priority": task["priority"],
                    "description": task["description"],
                }
                for task in tasks
            ],
        },
    )
    return {
        "tasks": tasks,
        "iteration": 0,
        "memory": memory,
        "planner_notes": reasoning,
        "coverage_goals": coverage_goals,
        "next_action": "execute" if any(t["status"] == "pending" for t in tasks) else "review",
        "status": "running",
    }


# ---------------------------------------------------------------------- execute
async def execute_node(state: WorkflowState) -> dict[str, Any]:
    workflow_id = state["workflow_id"]
    tasks = await load_tasks(workflow_id)
    pending = [
        task
        for task in tasks
        if task["status"] == "pending"
        and not (
            state["kind"] == "marketing"
            and state.get("approval_status") != "approved"
            and task["agent"] == "publisher"
        )
    ]
    if not pending:
        return {"tasks": tasks, "next_action": "review"}

    current_key = state.get("current_task_key")
    task = next((item for item in pending if item["key"] == current_key), None)
    task = task or sorted(pending, key=lambda item: (item["priority"], item["created_at"] or ""))[0]
    agent = task["agent"]
    if not is_known_agent(state["kind"], agent):
        await _update_workflow(
            workflow_id,
            status="failed",
            error=f"Task '{task['key']}' references unknown agent '{agent}'",
        )
        return {
            "tasks": tasks,
            "error": f"Unknown agent '{agent}'",
            "next_action": "finalize",
        }

    async with SessionLocal() as session:
        row = await session.get(Task, task["id"])
        if row:
            row.status = "running"
            row.started_at = utcnow()
            await session.commit()
    await _update_workflow(
        workflow_id,
        status="running",
        current_agent=agent,
        current_task=task["title"],
        current_task_key=task["key"],
    )
    await event_service.emit(
        workflow_id,
        "agent.started",
        agent=agent,
        task_key=task["key"],
        message=f"{agent_label(agent)} started: {task['title']}",
        data={"task": task["key"], "title": task["title"], "description": task["description"]},
    )

    memory = state.get("memory") or await _memory(state)
    try:
        llm = await settings_service.resolve_llm(state["user_id"])
        extra = {
            "campaign_id": state.get("campaign_id"),
            "approval_id": state.get("approval_id"),
            "feedback": state.get("feedback"),
            "revision": int(state.get("revisions") or 0) + 1,
            "publications": state.get("publications") or [],
            "brand_profile_id": (state.get("brief") or {}).get("brand_profile_id"),
            "schedule_posts": (state.get("brief") or {}).get("schedule_posts"),
        }
        ctx = AgentContext(
            workflow_id=workflow_id,
            user_id=state["user_id"],
            workflow_kind=state["kind"],
            task=task,
            brief=state.get("brief") or {},
            query=state.get("query") or "",
            llm=llm,
            prior_results=state.get("results") or [],
            memory=memory,
            extra=extra,
        )
        result = await asyncio.wait_for(
            agent_spec(agent).runner(ctx),
            timeout=max(settings.llm_timeout_seconds * 2 + 120, 240),
        )
        content = result.content or result.summary
        artifact_id = await ctx.save_artifact(
            content,
            summary=result.summary,
            content_type=result.content_type,
            meta={
                **result.meta,
                "structured": result.structured,
                "agent": agent,
                "task_key": task["key"],
                "task_title": task["title"],
            },
        )
    except Exception as exc:  # noqa: BLE001 - surfaced as a failed task
        logger.exception("Agent %s failed in workflow %s", agent, workflow_id)
        message = str(exc)[:1500]
        async with SessionLocal() as session:
            row = await session.get(Task, task["id"])
            if row:
                row.status = "failed"
                row.error = message
                row.completed_at = utcnow()
                await session.commit()
        await event_service.emit(
            workflow_id,
            "agent.failed",
            agent=agent,
            task_key=task["key"],
            message=f"{agent_label(agent)} failed: {message[:300]}",
            data={"error": message, "task": task["key"]},
        )
        tasks = await load_tasks(workflow_id)
        await _update_workflow(workflow_id, status="failed", error=message)
        return {
            "tasks": tasks,
            "error": f"{agent_label(agent)} failed: {message}",
            "next_action": "finalize",
            "current_task_key": None,
        }

    async with SessionLocal() as session:
        row = await session.get(Task, task["id"])
        if row:
            row.status = "completed"
            row.result_ref = artifact_id
            row.summary = result.summary[:4000]
            row.completed_at = utcnow()
            row.meta = {**(row.meta or {}), "is_mock": bool(result.meta.get("is_mock"))}
        workflow = await session.get(WorkflowRun, workflow_id)
        if workflow:
            campaign_id = result.state_updates.get("campaign_id")
            if campaign_id:
                workflow.meta = {**(workflow.meta or {}), "campaign_id": campaign_id}
            workflow.updated_at = utcnow()
        await session.commit()

    tasks = await load_tasks(workflow_id)
    results = list(state.get("results") or [])
    results.append(
        {
            "task_key": task["key"],
            "task_title": task["title"],
            "agent": agent,
            "status": "completed",
            "summary": result.summary[:2000],
            "artifact_id": artifact_id,
            "is_mock": bool(result.meta.get("is_mock")),
        }
    )
    updates: dict[str, Any] = {
        "tasks": tasks,
        "results": results,
        "current_task_key": None,
        "current_agent": agent,
        "next_action": "review",
        "error": None,
    }
    for key, value in result.state_updates.items():
        updates[key] = value
    await event_service.emit(
        workflow_id,
        "agent.completed",
        agent=agent,
        task_key=task["key"],
        message=f"{agent_label(agent)} completed",
        data={
            "summary": result.summary[:1200],
            "artifact_id": artifact_id,
            "is_mock": bool(result.meta.get("is_mock")),
            "structured": result.structured,
        },
    )
    return updates


# ----------------------------------------------------------------------- review
async def review_node(state: WorkflowState) -> dict[str, Any]:
    workflow_id = state["workflow_id"]
    kind = state["kind"]
    tasks = await load_tasks(workflow_id)
    if state.get("error"):
        return {"tasks": tasks, "next_action": "finalize", "planner_notes": state["error"]}

    drafts = await _load_drafts(workflow_id)
    approval = await _load_approval(workflow_id)
    approval_status = _approval_status(approval)
    publications = await _load_publications(workflow_id)
    async with SessionLocal() as session:
        analytics_count = len(
            (
                await session.execute(
                    select(AnalyticsRecord).where(AnalyticsRecord.workflow_id == workflow_id)
                )
            ).scalars().all()
        )
        report = (
            await session.execute(
                select(ResearchReport).where(ResearchReport.workflow_id == workflow_id)
            )
        ).scalars().first()
    findings = await _load_findings(workflow_id) if kind == "research" else []
    sources = await research_cache.for_workflow(workflow_id)

    drafts_payload = [
        {
            "id": draft.id,
            "platform": draft.platform,
            "title": draft.title,
            "body": draft.body[:900],
            "revision": draft.revision,
            "status": draft.status,
            "content_hash": draft.content_hash,
        }
        for draft in drafts
    ]
    results = state.get("results") or []
    feedback = state.get("feedback") or ""
    revisions = int(state.get("revisions") or 0)
    max_revisions = settings.max_content_revisions
    iteration = int(state.get("iteration") or 0)
    max_tasks = int(state.get("max_tasks") or (12 if kind == "marketing" else 14))
    approval_revision = int(((approval.meta or {}) if approval else {}).get("revision") or 0)
    latest_draft_revision = max((draft.revision for draft in drafts), default=0)
    rejection_addressed = bool(drafts) and latest_draft_revision > approval_revision

    if (
        kind == "marketing"
        and approval_status == "rejected"
        and not rejection_addressed
        and revisions >= max_revisions
    ):
        await event_service.emit(
            workflow_id,
            "planner.review",
            agent="planner",
            message="Revision budget exhausted after rejection — workflow stops without publishing.",
            data={"decision": "finalize", "reason": "max_revisions_reached"},
        )
        return {
            "tasks": tasks,
            "next_action": "finalize",
            "approval_status": "rejected",
            "planner_notes": "Revision budget exhausted; publishing remains blocked.",
        }

    llm = await settings_service.resolve_llm(state["user_id"])
    try:
        if kind == "marketing":
            context = {
                "brief": state.get("brief") or {},
                "tasks": tasks,
                "results": results,
                "drafts": drafts_payload,
                "feedback": feedback,
                "revisions": revisions,
                "max_revisions": max_revisions,
                "approval_status": approval_status,
                "publications": [
                    {"draft_id": item.draft_id, "platform": item.platform, "status": item.status}
                    for item in publications
                ],
                "analytics_done": analytics_count > 0 or bool(state.get("analytics_done")),
                "iteration": iteration,
                "max_tasks": max_tasks,
            }
            review = await llm.structured(
                PlannerReviewOutput,
                system=(
                    "You are GrowthBrain's planning supervisor reviewing a marketing workflow after "
                    "an agent step. Decide whether more work is needed. You cannot approve content; "
                    "only a human can. Publishing must never be planned before approval. Return JSON."
                ),
                user=(
                    f"Goal: {(state.get('brief') or {}).get('objective')}\n"
                    f"Completed tasks: {len([t for t in tasks if t['status'] == 'completed'])} / {len(tasks)}\n"
                    f"Drafts: {len(drafts_payload)}; approval status: {approval_status or 'not requested'}; "
                    f"publications: {len(publications)}.\n"
                    "Review coverage and decide. Use 'ready_for_approval' only when drafts exist and no "
                    "copywriter revision is pending. Use 'revision' when reviewer feedback exists. "
                    "Use 'finalize' only after the post-approval loop is complete."
                ),
                context=context,
                agent="planner",
            )
            decision = review.data.decision  # type: ignore[attr-defined]
            reasoning = review.data.reasoning  # type: ignore[attr-defined]
            summary = review.data.summary  # type: ignore[attr-defined]
            new_tasks = [task.model_dump() for task in review.data.new_tasks]  # type: ignore[attr-defined]
            remove_keys = list(review.data.remove_task_keys)  # type: ignore[attr-defined]
            coverage_summary = ""
        else:
            context = {
                "query": state.get("query"),
                "depth": state.get("depth"),
                "tasks": tasks,
                "results": results,
                "findings": findings,
                "sources": sources,
                "iteration": iteration,
                "max_tasks": max_tasks,
                "report_exists": bool(report),
            }
            review = await llm.structured(
                ResearchReviewOutput,
                system=(
                    "You are GrowthBrain's research coverage reviewer. Decide whether the evidence is "
                    "sufficient to synthesize an executive report. Prefer closing remaining gaps over "
                    "duplicating existing research. Return JSON."
                ),
                user=(
                    f"Research question: {state.get('query')}\nDepth: {state.get('depth')}\n"
                    f"Findings: {len(findings)}; sources: {len(sources)}; report exists: {bool(report)}.\n"
                    "Decide continue, add_tasks, synthesize or finalize. Never invent coverage."
                ),
                context=context,
                agent="research.planner",
            )
            decision = review.data.decision  # type: ignore[attr-defined]
            reasoning = review.data.reasoning  # type: ignore[attr-defined]
            summary = review.data.coverage_summary  # type: ignore[attr-defined]
            new_tasks = [task.model_dump() for task in review.data.new_tasks]  # type: ignore[attr-defined]
            remove_keys = []
            coverage_summary = review.data.coverage_summary  # type: ignore[attr-defined]
    except LLMError as exc:
        # Deterministic fallback when the planner-review LLM is unreachable or
        # returns unusable output. Marketing: if drafts exist, route to the
        # human approval gate so publishing can proceed. Research: synthesize
        # if findings exist, otherwise continue.
        logger.warning(
            "Planner review LLM failed for %s; using deterministic fallback: %s",
            workflow_id,
            str(exc)[:400],
        )
        if kind == "marketing":
            has_drafts = bool(drafts_payload)
            decision = "ready_for_approval" if has_drafts else "continue"
            reasoning = (
                f"DETERMINISTIC FALLBACK: planner-review LLM failed ({truncate(str(exc), 400)}); "
                f"routing to {decision}."
            )
            summary = f"Review fallback: {decision} ({len(drafts_payload)} draft(s))."
            new_tasks = []
            remove_keys = []
            coverage_summary = ""
        else:
            decision = "synthesize" if findings else "continue"
            reasoning = (
                f"DETERMINISTIC FALLBACK: planner-review LLM failed ({truncate(str(exc), 400)}); "
                f"routing to {decision}."
            )
            summary = f"Review fallback: {decision} ({len(findings)} finding(s))."
            new_tasks = []
            remove_keys = []
            coverage_summary = summary

    except Exception as exc:  # noqa: BLE001 - unexpected non-LLM errors
        logger.exception("Planner review failed for %s", workflow_id)
        message = f"Planner review failed: {str(exc)[:1200]}"
        await event_service.emit(
            workflow_id,
            "planner.review.failed",
            agent="planner",
            message=message,
            data={"error": message},
        )
        return {
            "tasks": tasks,
            "error": message,
            "next_action": "finalize",
            "iteration": iteration + 1,
        }

    await cancel_tasks(workflow_id, remove_keys)
    if kind == "marketing" and approval_status == "rejected":
        # Revision bookkeeping belongs to the graph, not the model. Any
        # copywriter revision task proposed by the LLM is discarded so the
        # same rejection can never spawn duplicate revisions.
        new_tasks = [task for task in new_tasks if task.get("agent") != "copywriter"]
        remove_keys = [key for key in remove_keys if not str(key).startswith("content_revision_")]
    exclude_agents = {"publisher"} if (kind == "marketing" and approval_status != "approved") else None
    if new_tasks:
        await add_tasks(
            workflow_id,
            new_tasks,
            kind=kind,
            iteration=iteration + 1,
            max_tasks=max_tasks,
            exclude_agents=exclude_agents,
        )

    tasks = await load_tasks(workflow_id)
    pending = [
        task
        for task in tasks
        if task["status"] == "pending"
        and not (exclude_agents and task["agent"] in exclude_agents)
    ]
    completed_agents = {task["agent"] for task in tasks if task["status"] == "completed"}
    pending_agents = {task["agent"] for task in pending}
    analytics_done = analytics_count > 0 or bool(state.get("analytics_done"))
    revisions_updated = revisions
    next_action = "execute"
    feedback_updated = state.get("feedback")

    if kind == "marketing":
        if approval_status == "rejected":
            # One rejection maps to exactly one revision request. The revision
            # number is derived from the rejected approval, never from a count
            # the model could inflate.
            if rejection_addressed:
                next_action = "execute" if pending else "prepare_approval"
                reasoning += (
                    f" Reviewer feedback was addressed by draft revision "
                    f"{latest_draft_revision}; re-submitting for approval."
                )
            elif max(revisions, approval_revision) >= max_revisions:
                next_action = "finalize"
                reasoning += " Revision budget exhausted; stopping without publishing."
            else:
                revisions_updated = max(revisions, approval_revision)
                revision_number = revisions_updated + 1
                feedback_updated = feedback or (
                    approval.decision_reason if approval else "Reviewer requested a revision."
                )
                await ensure_task(
                    state,
                    key=f"content_revision_{revision_number}",
                    agent="copywriter",
                    title="Revise drafts using approval feedback",
                    description=(
                        "Address the reviewer's feedback and regenerate every affected platform "
                        f"draft. Feedback: {feedback_updated or 'tighten the drafts and re-submit'}"
                    ),
                    priority=1,
                )
                tasks = await load_tasks(workflow_id)
                pending = [task for task in tasks if task["status"] == "pending"]
                next_action = "execute"
        elif decision == "ready_for_approval":
            if drafts and "copywriter" not in pending_agents:
                next_action = "prepare_approval"
            elif pending:
                next_action = "execute"
            else:
                next_action = "prepare_approval" if drafts else "finalize"
        elif decision == "finalize":
            if approval_status == "approved" and not analytics_done:
                await ensure_task(
                    state,
                    key="collect_analytics",
                    agent="analyst",
                    title="Collect post-publication analytics and feedback",
                    description="Interpret performance, label synthetic data and store durable insights.",
                    priority=2,
                )
                next_action = "execute"
            elif approval_status != "approved" and drafts:
                next_action = "prepare_approval"
            else:
                next_action = "finalize"
        else:  # continue / add_tasks / unknown
            if pending:
                next_action = "execute"
            elif "copywriter" in pending_agents:
                next_action = "execute"
            elif not drafts:
                if "strategist" not in completed_agents and "strategist" not in pending_agents:
                    await ensure_task(
                        state,
                        key="market_strategy",
                        agent="strategist",
                        title="Build positioning and content calendar",
                        description="Produce the strategy required before drafting.",
                        priority=3,
                    )
                elif "copywriter" not in completed_agents:
                    await ensure_task(
                        state,
                        key="content_drafts",
                        agent="copywriter",
                        title="Write platform-native drafts",
                        description="Create one draft per selected platform for human review.",
                        priority=4,
                    )
                next_action = "execute"
            elif approval_status != "approved":
                next_action = "prepare_approval"
            elif "publisher" not in completed_agents and "publisher" not in pending_agents:
                await ensure_task(
                    state,
                    key="publish_approved",
                    agent="publisher",
                    title="Publish approved content",
                    description="Independently verify the approval and publish each approved draft.",
                    priority=1,
                )
                next_action = "execute"
            elif not analytics_done and "analyst" not in pending_agents:
                await ensure_task(
                    state,
                    key="collect_analytics",
                    agent="analyst",
                    title="Collect post-publication analytics and feedback",
                    description="Interpret performance and store durable learnings.",
                    priority=2,
                )
                next_action = "execute"
            else:
                next_action = "finalize"
        if next_action == "prepare_approval" and "copywriter" in pending_agents:
            next_action = "execute"
    else:
        if decision == "add_tasks":
            next_action = "execute" if pending else "finalize"
        elif decision in ("synthesize", "finalize"):
            if report:
                next_action = "finalize"
            elif "research.synthesizer" not in pending_agents:
                await ensure_task(
                    state,
                    key="synthesize_report",
                    agent="research.synthesizer",
                    title="Write the executive research report",
                    description=(
                        "Synthesize source-linked findings, separate facts from inference and record "
                        "limitations."
                    ),
                    priority=1,
                )
                next_action = "execute"
            else:
                next_action = "execute"
        else:
            if pending:
                next_action = "execute"
            elif findings and "research.synthesizer" not in pending_agents:
                await ensure_task(
                    state,
                    key="synthesize_report",
                    agent="research.synthesizer",
                    title="Write the executive research report",
                    description="Synthesize findings into the executive report.",
                    priority=1,
                )
                next_action = "execute"
            else:
                next_action = "finalize"

    tasks = await load_tasks(workflow_id)
    if next_action == "execute" and not any(task["status"] == "pending" for task in tasks):
        next_action = "finalize"

    iteration_updated = iteration + 1
    await _update_workflow(workflow_id, iteration=iteration_updated, current_agent="planner")
    await event_service.emit(
        workflow_id,
        "planner.review",
        agent="planner",
        message=f"Planner review: {decision} → next: {next_action}",
        data={
            "decision": decision,
            "reasoning": reasoning,
            "summary": summary,
            "coverage_summary": coverage_summary,
            "next_action": next_action,
            "iteration": iteration_updated,
            "tasks_pending": [
                {"key": task["key"], "title": task["title"], "agent": task["agent"]}
                for task in tasks
                if task["status"] == "pending"
            ],
        },
    )
    return {
        "tasks": tasks,
        "results": results,
        "iteration": iteration_updated,
        "next_action": next_action,
        "feedback": feedback_updated,
        "revisions": revisions_updated,
        "approval_status": approval_status or state.get("approval_status"),
        "analytics_done": analytics_done,
        "planner_notes": reasoning,
        "coverage_goals": state.get("coverage_goals") or [],
        "draft_ids": [draft.id for draft in drafts],
        "campaign_id": (drafts[0].campaign_id if drafts and drafts[0].campaign_id else state.get("campaign_id")),
        "report_exists": bool(report),
    }


# -------------------------------------------------------------------- approval
async def prepare_approval_node(state: WorkflowState) -> dict[str, Any]:
    workflow_id = state["workflow_id"]
    drafts = await _load_drafts(workflow_id)
    eligible = [draft for draft in drafts if draft.status in ("draft", "awaiting_approval")]
    if not eligible:
        return {
            "next_action": "finalize",
            "error": "No drafts were available for the approval gate.",
        }
    approval = await approval_service.create_for_workflow(
        workflow_id,
        [draft.id for draft in eligible],
        campaign_id=next((draft.campaign_id for draft in eligible if draft.campaign_id), None),
        revision=max(draft.revision for draft in eligible),
    )
    await _update_workflow(
        workflow_id,
        status="awaiting_approval",
        approval_status="pending",
        current_agent="approval_gate",
        current_task="Awaiting human approval",
        current_task_key=None,
    )
    await event_service.emit(
        workflow_id,
        "approval.prepared",
        agent="approval_gate",
        message=f"Approval request {approval['id']} created for {len(eligible)} draft(s)",
        data={"approval": approval},
    )
    return {
        "approval_id": approval["id"],
        "approval_status": approval["status"],
        "draft_ids": approval["draft_ids"],
        "current_agent": "approval_gate",
        "next_action": "approval_gate",
        "status": "awaiting_approval",
    }


async def approval_gate_node(state: WorkflowState) -> dict[str, Any]:
    workflow_id = state["workflow_id"]
    approval = await _load_approval(workflow_id)
    if approval is None:
        return {
            "next_action": "finalize",
            "error": "Approval record disappeared before the gate.",
            "approval_status": "missing",
        }
    status = _approval_status(approval)
    if status == "pending":
        payload = {
            "approval_id": approval.id,
            "workflow_id": workflow_id,
            "draft_ids": list(approval.draft_ids or []),
            "expires_at": approval.expires_at.isoformat() if approval.expires_at else None,
            "message": "Human approval required. Publishing is blocked until a decision is recorded.",
        }
        # A resume value can arrive before this checkpoint exists (a fast human
        # decision while planning is still finishing). In that case LangGraph
        # hands the stale value to this interrupt immediately. Re-check the
        # database and interrupt again until a real decision is recorded, so an
        # early or stale resume can never skip the gate or trip it into an
        # error state.
        while status == "pending":
            interrupt(payload)
            approval = await _load_approval(workflow_id)
            if approval is None:
                return {
                    "next_action": "finalize",
                    "error": "Approval record disappeared while waiting.",
                    "approval_status": "missing",
                }
            status = _approval_status(approval)
        logger.info("Approval gate resolved for %s with status=%s", workflow_id, status)

    if status == "approved":
        await ensure_task(
            state,
            key="publish_approved",
            agent="publisher",
            title="Publish approved content",
            description="Independently verify the approval/content hash and publish each approved draft.",
            priority=1,
        )
        await _update_workflow(
            workflow_id,
            status="running",
            approval_status="approved",
            current_agent="publisher",
            current_task="Approval received — publisher queued",
            current_task_key=None,
        )
        return {
            "approval_id": approval.id,
            "approval_status": "approved",
            "feedback": None,
            "status": "running",
            "next_action": "execute",
            "current_agent": "publisher",
        }

    if status == "rejected":
        feedback = approval.decision_reason or "Reviewer rejected the drafts without a reason."
        await _update_workflow(
            workflow_id,
            status="running",
            approval_status="rejected",
            current_agent="planner",
            current_task="Approval rejected — planning a revision",
        )
        return {
            "approval_id": approval.id,
            "approval_status": "rejected",
            "feedback": feedback,
            "status": "running",
            "next_action": "review",
            "current_agent": "planner",
        }

    await _update_workflow(
        workflow_id,
        status="approval_expired" if status == "expired" else "blocked",
        approval_status=status or "unknown",
        current_agent=None,
        current_task="Approval not granted — publishing blocked",
    )
    return {
        "approval_id": approval.id,
        "approval_status": status or "unknown",
        "status": "blocked",
        "next_action": "finalize",
        "error": (
            "Approval expired before a human responded. Publishing remains blocked by policy."
            if status == "expired"
            else f"Approval status '{status}' does not permit publishing."
        ),
    }


# --------------------------------------------------------------------- finalize
async def finalize_node(state: WorkflowState) -> dict[str, Any]:
    workflow_id = state["workflow_id"]
    kind = state["kind"]
    tasks = await load_tasks(workflow_id)
    results = state.get("results") or []
    error = state.get("error")
    approval_status = state.get("approval_status") or ""
    publications = await _load_publications(workflow_id)
    drafts = await _load_drafts(workflow_id)

    if kind == "marketing":
        if error:
            status = "failed"
        elif approval_status == "approved" and publications:
            status = "completed"
        elif approval_status in ("rejected", "expired", "missing"):
            status = "blocked"
        elif drafts:
            status = "blocked"
        else:
            status = "failed" if error else "completed"
        published = [item for item in publications if item.status == "published"]
        scheduled = [item for item in publications if item.status == "scheduled"]
        mock = any((item.meta or {}).get("approval_id") for item in publications) and all(
            item.mode == "mock" for item in publications
        )
        summary_parts = [
            f"{len(drafts)} draft(s) generated across {len({d.platform for d in drafts})} platform(s).",
        ]
        if approval_status:
            summary_parts.append(f"Approval: {approval_status}.")
        if published:
            summary_parts.append(
                f"{len(published)} publication(s) recorded" + (" via the mock adapter." if mock else ".")
            )
        if scheduled:
            summary_parts.append(f"{len(scheduled)} publication(s) scheduled.")
        if approval_status != "approved":
            summary_parts.append(
                "No content was published because the mandatory human approval gate was not passed."
            )
        if error:
            summary_parts.append(f"Error: {error[:500]}")
        summary = " ".join(summary_parts)

        async with SessionLocal() as session:
            campaign_id = state.get("campaign_id")
            if not campaign_id and drafts:
                campaign_id = next((draft.campaign_id for draft in drafts if draft.campaign_id), None)
            campaign = await session.get(Campaign, campaign_id) if campaign_id else None
            if campaign:
                if status == "completed":
                    campaign.status = "published" if published else (
                        "scheduled" if scheduled else campaign.status
                    )
                elif status == "blocked":
                    campaign.status = "blocked"
            workflow = await session.get(WorkflowRun, workflow_id)
            if workflow:
                workflow.status = status
                workflow.result_summary = summary[:6000]
                workflow.error = error[:4000] if error else None
                workflow.approval_status = approval_status or workflow.approval_status
                workflow.completed_at = utcnow()
                workflow.current_agent = None
                workflow.current_task = "Workflow closed"
                workflow.updated_at = utcnow()
                workflow.meta = {
                    **(workflow.meta or {}),
                    "publication_count": len(publications),
                    "draft_count": len(drafts),
                    "approval_status": approval_status or None,
                }
            await session.commit()

        if status == "completed":
            await long_term_memory.store(
                user_id=state["user_id"],
                namespace="marketing",
                kind="campaign_outcome",
                key=f"campaign_outcome:{workflow_id}",
                content=summary,
                brand_profile_id=(state.get("brief") or {}).get("brand_profile_id"),
                meta={"workflow_id": workflow_id, "approval_status": approval_status},
            )
        await event_service.emit(
            workflow_id,
            "workflow.completed" if status == "completed" else "workflow.blocked",
            agent=None,
            message=f"Workflow {status}: {summary[:240]}",
            data={
                "status": status,
                "summary": summary,
                "approval_status": approval_status,
                "publications": len(publications),
            },
        )
        return {
            "tasks": tasks,
            "results": results,
            "status": status,
            "final_summary": summary,
            "publications": [
                {
                    "id": item.id,
                    "draft_id": item.draft_id,
                    "platform": item.platform,
                    "status": item.status,
                    "mode": item.mode,
                }
                for item in publications
            ],
            "next_action": "end",
        }

    # ---------------------------------------------------------------- research
    async with SessionLocal() as session:
        report = (
            await session.execute(
                select(ResearchReport).where(ResearchReport.workflow_id == workflow_id)
            )
        ).scalars().first()
        history = (
            await session.execute(
                select(ResearchHistory).where(ResearchHistory.workflow_id == workflow_id)
            )
        ).scalars().first()
        if error:
            status = "failed"
            summary = error
        elif report:
            status = "completed"
            summary = report.executive_summary
        else:
            status = "failed"
            summary = "No executive report was produced. Treat this run as incomplete."
        if history:
            history.status = status
            history.summary = summary[:4000]
            history.source_count = report.source_count if report else history.source_count
            history.completed_at = utcnow()
        workflow = await session.get(WorkflowRun, workflow_id)
        if workflow:
            workflow.status = status
            workflow.result_summary = summary[:6000]
            workflow.error = error[:4000] if error else None
            workflow.completed_at = utcnow()
            workflow.current_agent = None
            workflow.current_task = "Workflow closed"
            workflow.updated_at = utcnow()
            workflow.meta = {
                **(workflow.meta or {}),
                "report_id": report.id if report else None,
                "source_count": report.source_count if report else 0,
            }
        await session.commit()
        report_id = report.id if report else None

    if status == "completed":
        await long_term_memory.store(
            user_id=state["user_id"],
            namespace="research",
            kind="research_report",
            key=f"research:{workflow_id}",
            content=f"{state.get('query')}: {truncate(summary, 1500)}",
            meta={"workflow_id": workflow_id, "report_id": report_id},
        )
    await event_service.emit(
        workflow_id,
        "workflow.completed" if status == "completed" else "workflow.failed",
        agent=None,
        message=f"Research workflow {status}: {truncate(summary, 240)}",
        data={
            "status": status,
            "summary": truncate(summary, 1200),
            "report_id": report_id,
            "source_count": report.source_count if report else 0,
        },
    )
    return {
        "tasks": tasks,
        "results": results,
        "status": status,
        "final_summary": summary,
        "report_id": report_id,
        "report_exists": bool(report),
        "next_action": "end",
    }
