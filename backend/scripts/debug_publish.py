"""Debug: trace approval_id flow through publisher."""

from __future__ import annotations

import asyncio
import os
import sys
from types import SimpleNamespace

BACKEND_DIR = __import__("pathlib").Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

os.environ.setdefault("LLM_PROVIDER", "mock")
os.environ.setdefault("MOCK_EXTERNAL_APIS", "true")
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///./data/debug_publish.db")
os.environ.setdefault("CHECKPOINT_DB_PATH", "./data/debug_publish_checkpoints.db")
os.environ.setdefault("APPROVAL_TTL_MINUTES", "30")
os.environ.setdefault("FACEBOOK_PAGE_ID", "debug-page")
os.environ.setdefault("FACEBOOK_PAGE_ACCESS_TOKEN", "debug-token")

import httpx as _httpx  # noqa: E402
from app.database.base import SessionLocal, get_demo_user, init_db  # noqa: E402
from app.schemas.common import MarketingStartRequest  # noqa: E402
from app.services import publishing as publishing_module  # noqa: E402
from app.services.approval import approval_service  # noqa: E402
from app.services.workflows import (  # noqa: E402
    start_marketing,
    workflow_bundle,
)
from app.workflows.runtime import runtime  # noqa: E402


class _GraphResponse:
    status_code = 200

    def __init__(self, post_id: str):
        self._post_id = post_id

    def json(self):
        return {"id": self._post_id}


class _GraphClientStub:
    posts: list[str] = []

    def __init__(self, *args, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None

    async def post(self, url: str, **kwargs):
        post_id = f"dbg-{len(self.posts) + 1}"
        self.posts.append(post_id)
        print(f"  [DEBUG] Facebook POST to {url} -> post_id={post_id}")
        return _GraphResponse(post_id)


publishing_module.httpx = SimpleNamespace(
    AsyncClient=_GraphClientStub, HTTPError=_httpx.HTTPError
)


async def wait_for(workflow_id: str, statuses: set[str], timeout: float = 180):
    from app.database.models import WorkflowRun

    started = asyncio.get_event_loop().time()
    while asyncio.get_event_loop().time() - started < timeout:
        async with SessionLocal() as session:
            wf = await session.get(WorkflowRun, workflow_id)
            if wf and wf.status in statuses:
                return wf
        await asyncio.sleep(0.4)
    raise TimeoutError(f"Workflow {workflow_id} did not reach {statuses}")


async def decide(workflow_id: str, decision: str, reason: str = "ok", decided_by: str = "debug"):
    from sqlalchemy import select
    from app.database.models import Approval

    async with SessionLocal() as session:
        appr = (
            await session.execute(
                select(Approval).where(Approval.workflow_id == workflow_id).order_by(
                    Approval.requested_at.desc()
                )
            )
        ).scalars().first()
        if appr is None:
            raise RuntimeError("No approval found")
        appr_id = appr.id
    await approval_service.decide(appr_id, decision, reason=reason, decided_by=decided_by)
    await runtime.resume(workflow_id, "marketing", {"decision": decision})


async def main():
    await init_db()
    await runtime.startup()
    try:
        async with SessionLocal() as session:
            user = await get_demo_user(session)
        wf = await start_marketing(
            user.id,
            MarketingStartRequest(
                product_name="DebugProduct",
                product_description="A debug product for tracing approval flow.",
                objective="Get 5 signups",
                target_audience="Debug users",
                brand_voice="Direct",
                platforms=["facebook"],
                campaign_name="Debug Campaign",
                duration_days=7,
            ),
        )
        print(f"[DEBUG] Started workflow {wf.id}")

        wf = await wait_for(wf.id, {"awaiting_approval"})
        print(f"[DEBUG] Workflow awaiting approval: status={wf.status}, approval_status={wf.approval_status}")

        async with SessionLocal() as session:
            from sqlalchemy import select
            from app.database.models import Approval
            appr = (
                await session.execute(
                    select(Approval).where(Approval.workflow_id == wf.id).order_by(
                        Approval.requested_at.desc()
                    )
                )
            ).scalars().first()
            print(f"[DEBUG] Approval id={appr.id} status={appr.status}")

        await decide(wf.id, "approve", reason="debug approve", decided_by="debug")

        wf = await wait_for(wf.id, {"completed", "blocked", "failed"}, timeout=240)
        print(f"[DEBUG] Final workflow status: {wf.status}, error: {wf.error}")

        bundle = await workflow_bundle(wf.id)
        print(f"[DEBUG] Publications: {[(p.platform, p.status, p.adapter, p.mode) for p in bundle.publications]}")
    finally:
        await runtime.shutdown()


if __name__ == "__main__":
    asyncio.run(main())
