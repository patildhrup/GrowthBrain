"""End-to-end smoke test using the deterministic mock provider.

Run from the backend directory:

    venv\\Scripts\\python.exe scripts\\e2e_mock.py

It exercises the real LangGraph graphs, the real SQL persistence layer, the
real approval interrupt/resume path and the real mock publisher. No external
network calls are made.
"""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

os.environ.setdefault("LLM_PROVIDER", "mock")
os.environ.setdefault("MOCK_EXTERNAL_APIS", "true")
os.environ.setdefault("PUBLISHING_MODE", "mock")
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///./data/e2e_mock.db")
os.environ.setdefault("CHECKPOINT_DB_PATH", "./data/e2e_mock_checkpoints.db")
os.environ.setdefault("APPROVAL_TTL_MINUTES", "30")

from sqlalchemy import select  # noqa: E402

from app.core.utils import utcnow  # noqa: E402
from app.database.base import SessionLocal, get_demo_user, init_db  # noqa: E402
from app.database.models import Approval, Publication, WorkflowRun  # noqa: E402
from app.schemas.common import MarketingStartRequest, ResearchStartRequest  # noqa: E402
from app.services.approval import approval_service  # noqa: E402
from app.services.workflows import start_marketing, start_research, workflow_bundle  # noqa: E402
from app.workflows.runtime import runtime  # noqa: E402


async def wait_for(workflow_id: str, statuses: set[str], timeout: float = 180) -> WorkflowRun:
    started = asyncio.get_event_loop().time()
    last = None
    while asyncio.get_event_loop().time() - started < timeout:
        async with SessionLocal() as session:
            workflow = await session.get(WorkflowRun, workflow_id)
            if workflow is not None:
                current = (workflow.status, workflow.current_agent, workflow.current_task)
                if current != last:
                    print(f"  status={workflow.status} agent={workflow.current_agent} task={workflow.current_task}")
                    last = current
                if workflow.status in statuses:
                    return workflow
        await asyncio.sleep(0.4)
    raise TimeoutError(f"Workflow {workflow_id} did not reach {statuses}")


async def pending_approval(workflow_id: str) -> Approval:
    async with SessionLocal() as session:
        approval = (
            await session.execute(
                select(Approval)
                .where(Approval.workflow_id == workflow_id, Approval.status == "pending")
                .order_by(Approval.requested_at.desc())
            )
        ).scalars().first()
        if approval is None:
            raise RuntimeError(f"No pending approval for {workflow_id}")
        return approval


async def decide(workflow_id: str, decision: str, reason: str | None = None) -> None:
    approval = await pending_approval(workflow_id)
    await approval_service.decide(
        approval.id, decision, reason=reason, decided_by="e2e-reviewer"
    )
    await runtime.resume(workflow_id, "marketing", {"decision": decision})


async def marketing_flow() -> None:
    print("\n=== Marketing: reject then revise then approve ===")
    async with SessionLocal() as session:
        user = await get_demo_user(session)
    workflow = await start_marketing(
        user.id,
        MarketingStartRequest(
            product_name="SignalForge",
            product_description=(
                "SignalForge helps B2B revenue teams turn messy market signals into "
                "prioritised account plays with an audit trail."
            ),
            objective="Book 20 qualified discovery calls in 6 weeks",
            target_audience="Revenue operations leaders at 100-800 person B2B SaaS companies",
            brand_voice="Direct, evidence-led, allergic to hype",
            platforms=["linkedin", "x"],
            website="https://signalforge.example.com",
            campaign_name="SignalForge Q1 demand test",
            duration_days=21,
        ),
    )
    print(f"started marketing workflow {workflow.id}")
    await wait_for(workflow.id, {"awaiting_approval"})
    print("rejecting first approval")
    await decide(workflow.id, "reject", "Too generic in the opening. Lead with the handoff problem.")
    await wait_for(workflow.id, {"awaiting_approval"}, timeout=180)
    print("approving second approval")
    await decide(workflow.id, "approve", "On-message now.")
    result = await wait_for(workflow.id, {"completed", "blocked", "failed"}, timeout=240)
    async with SessionLocal() as session:
        publications = (
            await session.execute(
                select(Publication).where(Publication.workflow_id == workflow.id)
            )
        ).scalars().all()
    print(f"marketing final status: {result.status}")
    print(f"publications: {[(p.platform, p.status, p.mode) for p in publications]}")
    bundle = await workflow_bundle(workflow.id)
    print(f"events: {len(bundle.events)} drafts: {len(bundle.drafts)} outputs: {len(bundle.outputs)}")
    assert result.status == "completed", result.error
    assert publications and all(p.status == "published" for p in publications)
    assert all(p.mode == "mock" for p in publications)
    print("marketing flow OK")


async def research_flow() -> None:
    print("\n=== Research: full report ===")
    async with SessionLocal() as session:
        user = await get_demo_user(session)
    workflow = await start_research(
        user.id,
        ResearchStartRequest(
            query=(
                "Should a mid-market B2B SaaS company build its agent orchestration "
                "layer on LangGraph or a managed workflow platform in 2026?"
            ),
            depth=2,
            focus_areas=["ecosystem maturity", "operational risk"],
        ),
    )
    print(f"started research workflow {workflow.id}")
    result = await wait_for(workflow.id, {"completed", "failed"}, timeout=240)
    bundle = await workflow_bundle(workflow.id)
    print(f"research final status: {result.status}")
    print(f"report: {bool(bundle.report)} sources: {bundle.report.source_count if bundle.report else 0}")
    assert result.status == "completed", result.error
    assert bundle.report is not None
    assert bundle.report.report_markdown.strip()
    print("research flow OK")


async def main() -> None:
    await init_db()
    await runtime.startup()
    try:
        await marketing_flow()
        await research_flow()
    finally:
        await runtime.shutdown()
    print("\nALL MOCK E2E CHECKS PASSED")


if __name__ == "__main__":
    asyncio.run(main())
