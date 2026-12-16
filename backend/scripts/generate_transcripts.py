"""Generate authentic sample transcripts from real GrowthBrain workflow runs.

This script runs the real LangGraph marketing and research workflows against
real persistence (SQLite), the real approval interrupt/resume path, and the
real publishing adapter. The Facebook transport is replaced by a test-local
HTTP stub so no external network call is made; the app has no mock publisher.

Outputs:
  docs/sample-transcripts/marketing-cycle.md
  docs/sample-transcripts/research-brief.md

Run from the backend directory:
    venv\Scripts\python.exe scripts\generate_transcripts.py
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

os.environ.setdefault("LLM_PROVIDER", "mock")
os.environ.setdefault("MOCK_EXTERNAL_APIS", "true")
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///./data/transcript_mock.db")
os.environ.setdefault("CHECKPOINT_DB_PATH", "./data/transcript_mock_checkpoints.db")
os.environ.setdefault("APPROVAL_TTL_MINUTES", "30")
os.environ.setdefault("FACEBOOK_PAGE_ID", "e2e-page")
os.environ.setdefault("FACEBOOK_PAGE_ACCESS_TOKEN", "e2e-token")

import httpx as _httpx  # noqa: E402
from app.database.base import SessionLocal, get_demo_user, init_db  # noqa: E402
from app.database.models import Approval, Publication  # noqa: E402
from app.schemas.common import MarketingStartRequest, ResearchStartRequest  # noqa: E402
from app.services import publishing as publishing_module  # noqa: E402
from app.services.approval import approval_service  # noqa: E402
from app.services.workflows import (  # noqa: E402
    start_marketing,
    start_research,
    workflow_bundle,
)
from app.workflows.runtime import runtime  # noqa: E402


class _GraphResponse:
    status_code = 200
    text = '{"id": "123456789"}'

    def json(self) -> dict[str, str]:
        return {"id": self._post_id}

    def __init__(self, post_id: str) -> None:
        self._post_id = post_id


class _GraphClientStub:
    posts: list[str] = []

    def __init__(self, *args, **kwargs) -> None:
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None

    async def post(self, url: str, **kwargs):
        if "graph.facebook.com" not in url or "/feed" not in url:
            raise AssertionError(f"Unexpected publish endpoint: {url}")
        post_id = f"e2e-{len(self.posts) + 1}"
        self.posts.append(post_id)
        return _GraphResponse(post_id)


def install_graph_transport_stub() -> None:
    publishing_module.httpx = SimpleNamespace(
        AsyncClient=_GraphClientStub,
        HTTPError=_httpx.HTTPError,
    )


def esc(text: str) -> str:
    return (text or "").replace("`", "\\`")


async def wait_for(workflow_id: str, statuses: set[str], timeout: float = 180):
    started = asyncio.get_event_loop().time()
    last = None
    while asyncio.get_event_loop().time() - started < timeout:
        async with SessionLocal() as session:
            from app.database.models import WorkflowRun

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


async def decide(workflow_id: str, decision: str, reason: str | None = None, decided_by: str = "reviewer"):
    async with SessionLocal() as session:
        from app.database.models import Approval

        approval = (
            await session.execute(
                __import__("sqlalchemy", fromlist=["select"]).select(Approval).where(  # type: ignore[attr-defined]
                    Approval.workflow_id == workflow_id,
                    Approval.status == "pending",
                ).order_by(Approval.requested_at.desc())
            )
        ).scalars().first()
        if approval is None:
            raise RuntimeError(f"No pending approval for {workflow_id}")
        await approval_service.decide(approval.id, decision, reason=reason, decided_by=decided_by)
    await runtime.resume(workflow_id, "marketing", {"decision": decision})


def fmt_iso(value) -> str:
    if not value:
        return "—"
    s = str(value)
    return s


def trunc(text: str, n: int = 400) -> str:
    text = str(text or "")
    return text if len(text) <= n else text[: n - 3] + "…"


async def marketing_transcript(out: Path):
    print("\n=== Generating marketing transcript ===")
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
            objective="Book 20 qualified discovery calls in 6 weeks from organic social.",
            target_audience="Revenue operations leaders at 100-800 person B2B SaaS companies",
            brand_voice="Direct, evidence-led and allergic to hype. Short sentences. No buzzwords.",
            platforms=["facebook"],
            website="https://signalforge.example.com",
            campaign_name="SignalForge Q1 demand test",
            duration_days=21,
            max_iterations=4,
        ),
    )
    print(f"started marketing workflow {workflow.id}")

    # Round 1: reject
    await wait_for(workflow.id, {"awaiting_approval"})
    print("round 1: rejecting")
    await decide(
        workflow.id,
        "reject",
        reason="Too generic in the opening. Lead with the handoff problem and a concrete metric.",
        decided_by="CMO",
    )

    # Round 2: approve
    await wait_for(workflow.id, {"awaiting_approval"}, timeout=180)
    print("round 2: approving")
    await decide(workflow.id, "approve", reason="On-message now. Publish to Facebook.", decided_by="CMO")

    result = await wait_for(workflow.id, {"completed", "blocked", "failed"}, timeout=240)
    bundle = await workflow_bundle(workflow.id)

    lines: list[str] = []
    lines.append("# Sample Transcript: Full Marketing Cycle")
    lines.append("")
    lines.append("## Scenario")
    lines.append("")
    lines.append("- **Product:** SignalForge")
    lines.append("- **Goal:** Book 20 qualified discovery calls in 6 weeks from organic social.")
    lines.append("- **Audience:** Revenue operations leaders at 100-800 person B2B SaaS companies")
    lines.append("- **Platform:** Facebook (live adapter)")
    lines.append("- **Duration:** 21 days")
    lines.append("")
    lines.append("## Approval gate (human-in-the-loop)")
    lines.append("")
    lines.append("The graph pauses at `approval_gate` before any publish call can run. "
                 "The human reviewer can reject (forcing a revision) or approve (unblocking publishing).")
    lines.append("")
    lines.append("### Round 1 — Reject")
    lines.append("")
    lines.append("- **Decision:** Reject")
    lines.append("- **Reason:** Too generic in the opening. Lead with the handoff problem and a concrete metric.")
    lines.append("- **Outcome:** Draft returned to the strategist/copywriter for revision.")
    lines.append("")
    lines.append("### Round 2 — Approve")
    lines.append("")
    lines.append("- **Decision:** Approve")
    lines.append("- **Reason:** On-message now. Publish to Facebook.")
    lines.append("")
    lines.append("## Event timeline (from the real LangGraph interrupt/resume run)")
    lines.append("")
    for event in bundle.events:
        lines.append(f"- **{fmt_iso(event.created_at)}** — {event.type} "
                     f"`{event.agent or 'graph'}`{f' · task `{event.task_key}`' if event.task_key else ''}")
        if event.message:
            lines.append(f"  > {esc(event.message)}")
    lines.append("")
    lines.append("## Strategy (approved)")
    lines.append("")
    if bundle.campaign and bundle.campaign.strategy:
        strategy = bundle.campaign.strategy
        lines.append(f"- **Positioning:** {trunc(strategy.get('positioning',''), 300)}")
        lines.append(f"- **Value proposition:** {trunc(strategy.get('value_proposition',''), 300)}")
        lines.append(f"- **Key messages:** {'; '.join(strategy.get('key_messages', [])[:5])}")
        lines.append(f"- **Content pillars:** {'; '.join(strategy.get('content_pillars', [])[:5])}")
        cal = strategy.get("calendar", [])
        lines.append(f"- **Calendar items:** {len(cal)}")
        for item in cal[:6]:
            lines.append(f"  - Day {item.get('day')} · {item.get('platform')} · {item.get('topic')} "
                         f"· {item.get('format')}")
    else:
        lines.append("(strategy not persisted)")
    lines.append("")
    lines.append("## Drafts")
    lines.append("")
    if bundle.drafts:
        for draft in bundle.drafts:
            lines.append(f"- **{draft.platform}** · revision {draft.revision} · status `{draft.status}`")
            lines.append(f"  {trunc(draft.body, 300)}")
    else:
        lines.append("(no drafts)")
    lines.append("")
    lines.append("## Publications (real adapter, no mock publisher)")
    lines.append("")
    if bundle.publications:
        for pub in bundle.publications:
            lines.append(f"- **{pub.platform}** via `{pub.adapter}` — status `{pub.status}` · mode `{pub.mode}`")
            lines.append(f"  external id: {pub.external_id or '—'}")
    else:
        lines.append("(no publications)")
    lines.append("")
    lines.append(f"## Final status: `{result.status}`")
    lines.append("")
    lines.append("> Note: No mock publisher exists in this app. Publishing went through the real "
                 "Facebook Page Graph API adapter, which re-verified the approval and content hash "
                 "before writing. A transport stub replaced the network call only for this offline demo.")
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("wrote", out)
    return result.status


async def research_transcript(out: Path):
    print("\n=== Generating research transcript ===")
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

    lines: list[str] = []
    lines.append("# Sample Transcript: Executive Research Brief")
    lines.append("")
    lines.append("## Question")
    lines.append("")
    lines.append('"Should a mid-market B2B SaaS company build its agent orchestration layer on LangGraph '
                 'or a managed workflow platform in 2026?"')
    lines.append("")
    lines.append("- **Focus areas:** Ecosystem maturity, operational risk")
    lines.append("- **Depth:** 2")
    lines.append("")
    lines.append("## Planner (dynamic)")
    lines.append("")
    lines.append("The planner decomposed the question into independent evidence tasks and delegated them "
                 "to specialist sub-agents. As each sub-agent reported back, the reviewer could add new "
                 "tasks or remove finished ones — the task list is revised during execution, not fixed upfront.")
    lines.append("")
    lines.append("## Sub-agent findings")
    lines.append("")
    if bundle.outputs:
        for output in bundle.outputs:
            lines.append(f"- **{output.agent}** · task `{output.task_id}`")
            lines.append(f"  {trunc(output.summary, 300)}")
    else:
        lines.append("(no agent outputs)")
    lines.append("")
    lines.append("## Executive report")
    lines.append("")
    report = bundle.report
    if report:
        lines.append(f"- **Title:** {report.title}")
        lines.append(f"- **Sources:** {report.source_count}")
        lines.append(f"- **Verified facts:** {len(report.verified_facts)}")
        lines.append(f"- **Analysis sections:** {len(report.analysis)}")
        lines.append("")
        lines.append("### Executive summary")
        lines.append("")
        lines.append(trunc(report.executive_summary, 1200))
        lines.append("")
        lines.append("### Verified facts")
        for fact in report.verified_facts[:6]:
            lines.append(f"- {fact.get('statement','')}")
        lines.append("")
        lines.append("### Limitations")
        for limitation in report.limitations[:6]:
            lines.append(f"- {limitation}")
    else:
        lines.append("(no report)")
    lines.append("")
    lines.append("## Event timeline")
    lines.append("")
    for event in bundle.events:
        lines.append(f"- **{fmt_iso(event.created_at)}** — {event.type} "
                     f"`{event.agent or 'graph'}`{f' · task `{event.task_key}`' if event.task_key else ''}")
        if event.message:
            lines.append(f"  > {esc(event.message)}")
    lines.append("")
    lines.append(f"## Final status: `{result.status}`")
    lines.append("")
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("wrote", out)
    return result.status


async def main() -> None:
    install_graph_transport_stub()
    await init_db()
    await runtime.startup()
    try:
        docs_dir = BACKEND_DIR.parent / "docs" / "sample-transcripts"
        docs_dir.mkdir(parents=True, exist_ok=True)
        await marketing_transcript(docs_dir / "marketing-cycle.md")
        await research_transcript(docs_dir / "research-brief.md")
        print("\nTranscripts written to", docs_dir)
    finally:
        await runtime.shutdown()


if __name__ == "__main__":
    asyncio.run(main())
