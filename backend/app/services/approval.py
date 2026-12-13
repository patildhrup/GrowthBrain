from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

from sqlalchemy import desc, select, update

from app.core.config import settings
from app.core.errors import ApprovalError, NotFoundError
from app.core.utils import as_utc, draft_content_hash, sha256_text, utcnow
from app.database.base import SessionLocal
from app.database.models import (
    Approval,
    Campaign,
    ContentDraft,
    Publication,
    WorkflowRun,
)
from app.services.events import event_service

logger = logging.getLogger(__name__)


def computed_draft_hash(draft: ContentDraft) -> str:
    """Hash the live content, not the cached column.

    An edit that bypasses the copywriter (e.g. a direct database write) still
    changes this value, so an approval pinned to the old content can never be
    used to publish the new content.
    """
    return draft_content_hash(
        draft.platform, draft.title, draft.body, draft.hashtags or [], draft.cta
    )


def draft_bundle_hash(drafts: list[ContentDraft]) -> str:
    return sha256_text("|".join(sorted(computed_draft_hash(draft) for draft in drafts)))


def draft_to_dict(draft: ContentDraft) -> dict[str, Any]:
    return {
        "id": draft.id,
        "workflow_id": draft.workflow_id,
        "platform": draft.platform,
        "title": draft.title,
        "body": draft.body,
        "hashtags": draft.hashtags or [],
        "cta": draft.cta,
        "status": draft.status,
        "revision": draft.revision,
        "content_hash": draft.content_hash,
        "created_at": draft.created_at.isoformat() if draft.created_at else None,
    }


def approval_to_dict(approval: Approval) -> dict[str, Any]:
    return {
        "id": approval.id,
        "workflow_id": approval.workflow_id,
        "campaign_id": approval.campaign_id,
        "draft_ids": approval.draft_ids or [],
        "content_hash": approval.content_hash,
        "status": approval.status,
        "requested_at": approval.requested_at.isoformat() if approval.requested_at else None,
        "expires_at": approval.expires_at.isoformat() if approval.expires_at else None,
        "decided_at": approval.decided_at.isoformat() if approval.decided_at else None,
        "decided_by": approval.decided_by,
        "decision_reason": approval.decision_reason,
        "meta": approval.meta or {},
    }


class ApprovalService:
    """Mandatory human approval.

    Security properties:
      * Only a human-facing API route can decide an approval.
      * Decisions are atomic (``UPDATE ... WHERE status = 'pending'``).
      * The approved bundle is pinned to the exact content hashes shown to the
        reviewer. Editing drafts invalidates the approval.
      * Publishing tools verify approval again, independent of graph state.
      * Pending approvals expire; expiry never publishes.
    """

    async def create_for_workflow(
        self,
        workflow_id: str,
        draft_ids: list[str],
        *,
        campaign_id: str | None = None,
        ttl_minutes: int | None = None,
        revision: int = 1,
    ) -> dict[str, Any]:
        if not draft_ids:
            raise ApprovalError("Cannot create an approval without drafts")
        ttl = ttl_minutes or settings.approval_ttl_minutes
        async with SessionLocal() as session:
            existing = (
                await session.execute(
                    select(Approval).where(
                        Approval.workflow_id == workflow_id,
                        Approval.status == "pending",
                    )
                )
            ).scalars().first()
            if existing:
                return approval_to_dict(existing)

            drafts = (
                await session.execute(
                    select(ContentDraft).where(ContentDraft.id.in_(draft_ids))
                )
            ).scalars().all()
            if len(drafts) != len(set(draft_ids)):
                raise ApprovalError("One or more drafts could not be found for approval")
            for draft in drafts:
                if draft.workflow_id != workflow_id:
                    raise ApprovalError("Draft belongs to a different workflow")
                draft.status = "awaiting_approval"
                # Keep the cached hash aligned with the reviewed content.
                draft.content_hash = computed_draft_hash(draft)
            content_hash = draft_bundle_hash(list(drafts))
            now = utcnow()
            approval = Approval(
                workflow_id=workflow_id,
                campaign_id=campaign_id,
                draft_ids=[draft.id for draft in drafts],
                content_hash=content_hash,
                status="pending",
                requested_at=now,
                expires_at=now + timedelta(minutes=ttl),
                meta={"revision": revision, "draft_count": len(drafts)},
            )
            session.add(approval)
            workflow = await session.get(WorkflowRun, workflow_id)
            if workflow:
                workflow.status = "awaiting_approval"
                workflow.approval_status = "pending"
                workflow.current_agent = "approval_gate"
                workflow.current_task = "Awaiting human approval"
                workflow.updated_at = now
            await session.commit()
            await session.refresh(approval)
            payload = approval_to_dict(approval)
            drafts_payload = [draft_to_dict(draft) for draft in drafts]

        await event_service.emit(
            workflow_id,
            "approval.required",
            agent="approval_gate",
            message=f"{len(draft_ids)} draft(s) ready — human approval required",
            data={
                "approval": payload,
                "drafts": drafts_payload,
                "expires_at": payload["expires_at"],
            },
        )
        return payload

    async def get(self, approval_id: str) -> dict[str, Any] | None:
        async with SessionLocal() as session:
            approval = await session.get(Approval, approval_id)
            return approval_to_dict(approval) if approval else None

    async def get_for_workflow(
        self, workflow_id: str, *, status: str | None = None
    ) -> dict[str, Any] | None:
        async with SessionLocal() as session:
            stmt = select(Approval).where(Approval.workflow_id == workflow_id)
            if status:
                stmt = stmt.where(Approval.status == status)
            approval = (
                await session.execute(stmt.order_by(desc(Approval.requested_at)))
            ).scalars().first()
            return approval_to_dict(approval) if approval else None

    async def get_detail(self, approval_id: str) -> dict[str, Any]:
        async with SessionLocal() as session:
            approval = await session.get(Approval, approval_id)
            if approval is None:
                raise NotFoundError(f"Approval '{approval_id}' not found")
            drafts = (
                await session.execute(
                    select(ContentDraft)
                    .where(ContentDraft.id.in_(approval.draft_ids or []))
                    .order_by(ContentDraft.created_at)
                )
            ).scalars().all()
            workflow = await session.get(WorkflowRun, approval.workflow_id)
            payload = approval_to_dict(approval)
            payload["drafts"] = [draft_to_dict(draft) for draft in drafts]
            payload["workflow_title"] = workflow.title if workflow else None
            payload["workflow_status"] = workflow.status if workflow else None
            return payload

    async def list_approvals(
        self,
        *,
        status: str | None = None,
        limit: int = 50,
        user_id: str | None = None,
    ) -> list[dict[str, Any]]:
        async with SessionLocal() as session:
            stmt = select(Approval)
            if status:
                stmt = stmt.where(Approval.status == status)
            if user_id:
                stmt = stmt.join(WorkflowRun, WorkflowRun.id == Approval.workflow_id).where(
                    WorkflowRun.user_id == user_id
                )
            rows = (
                await session.execute(stmt.order_by(desc(Approval.requested_at)).limit(limit))
            ).scalars().all()
            workflow_ids = [row.workflow_id for row in rows]
            workflows = {}
            if workflow_ids:
                workflows = {
                    item.id: item
                    for item in (
                        await session.execute(
                            select(WorkflowRun).where(WorkflowRun.id.in_(workflow_ids))
                        )
                    ).scalars().all()
                }
            draft_ids = [draft_id for row in rows for draft_id in (row.draft_ids or [])]
            drafts = {}
            if draft_ids:
                drafts = {
                    item.id: draft_to_dict(item)
                    for item in (
                        await session.execute(
                            select(ContentDraft).where(ContentDraft.id.in_(draft_ids))
                        )
                    ).scalars().all()
                }
            output = []
            for row in rows:
                payload = approval_to_dict(row)
                workflow = workflows.get(row.workflow_id)
                payload["workflow_title"] = workflow.title if workflow else None
                payload["workflow_status"] = workflow.status if workflow else None
                payload["drafts"] = [drafts[d] for d in (row.draft_ids or []) if d in drafts]
                output.append(payload)
            return output

    async def decide(
        self,
        approval_id: str,
        decision: str,
        *,
        reason: str | None = None,
        decided_by: str = "demo-user",
    ) -> dict[str, Any]:
        if decision not in ("approve", "reject"):
            raise ApprovalError("Decision must be 'approve' or 'reject'")
        now = utcnow()
        async with SessionLocal() as session:
            approval = await session.get(Approval, approval_id)
            if approval is None:
                raise NotFoundError(f"Approval '{approval_id}' not found")
            if approval.status == "pending" and as_utc(approval.expires_at) <= now:
                await session.execute(
                    update(Approval)
                    .where(Approval.id == approval_id, Approval.status == "pending")
                    .values(status="expired", decided_at=now, decision_reason="Approval request expired")
                )
                workflow = await session.get(WorkflowRun, approval.workflow_id)
                if workflow:
                    workflow.approval_status = "expired"
                    workflow.status = "approval_expired"
                await session.commit()
                await event_service.emit(
                    approval.workflow_id,
                    "approval.expired",
                    agent="approval_gate",
                    message="Approval expired before a human responded. Publishing remains blocked.",
                    data={"approval_id": approval_id},
                )
                raise ApprovalError(
                    "This approval request has expired. Publishing is blocked; restart the campaign "
                    "or create a fresh approval."
                )
            if approval.status != "pending":
                raise ApprovalError(
                    f"Approval is already '{approval.status}' and can no longer be decided."
                )

            drafts = (
                await session.execute(
                    select(ContentDraft).where(ContentDraft.id.in_(approval.draft_ids or []))
                )
            ).scalars().all()
            if draft_bundle_hash(list(drafts)) != approval.content_hash:
                raise ApprovalError(
                    "Draft content changed after the approval was requested. "
                    "Reject and regenerate, or request a fresh approval."
                )

            new_status = "approved" if decision == "approve" else "rejected"
            result = await session.execute(
                update(Approval)
                .where(Approval.id == approval_id, Approval.status == "pending")
                .values(
                    status=new_status,
                    decided_at=now,
                    decided_by=decided_by[:120],
                    decision_reason=(reason or "")[:2000] or None,
                )
            )
            if result.rowcount != 1:
                await session.rollback()
                raise ApprovalError("Approval was already decided by another request.")

            for draft in drafts:
                draft.status = "approved" if decision == "approve" else "rejected"
            workflow = await session.get(WorkflowRun, approval.workflow_id)
            if workflow:
                workflow.approval_status = new_status
                workflow.status = "running"
                workflow.current_agent = "approval_gate"
                workflow.current_task = "Approval received — resuming workflow"
                workflow.updated_at = now
            campaign = None
            if approval.campaign_id:
                campaign = await session.get(Campaign, approval.campaign_id)
            if campaign is None and drafts:
                campaign = await session.get(Campaign, drafts[0].campaign_id) if drafts[0].campaign_id else None
            if campaign:
                campaign.status = "approved" if decision == "approve" else "revision"
            await session.commit()
            await session.refresh(approval)
            payload = approval_to_dict(approval)

        await event_service.emit(
            approval.workflow_id,
            "approval.resolved",
            agent="approval_gate",
            message=(
                "Content approved — publisher may proceed after verifying the content hash."
                if decision == "approve"
                else "Content rejected — workflow will request a revision."
            ),
            data={
                "approval_id": approval_id,
                "decision": new_status,
                "reason": reason,
                "decided_by": decided_by,
            },
        )
        return payload

    async def expire_due(self) -> list[dict[str, Any]]:
        now = utcnow()
        expired: list[dict[str, Any]] = []
        async with SessionLocal() as session:
            rows = (
                await session.execute(
                    select(Approval).where(
                        Approval.status == "pending",
                        Approval.expires_at <= now,
                    )
                )
            ).scalars().all()
            for approval in rows:
                result = await session.execute(
                    update(Approval)
                    .where(Approval.id == approval.id, Approval.status == "pending")
                    .values(
                        status="expired",
                        decided_at=now,
                        decision_reason="Expired with no human response — publishing blocked by policy.",
                    )
                )
                if result.rowcount != 1:
                    continue
                workflow = await session.get(WorkflowRun, approval.workflow_id)
                if workflow:
                    workflow.approval_status = "expired"
                    workflow.status = "approval_expired"
                    workflow.updated_at = now
                for draft in (
                    await session.execute(
                        select(ContentDraft).where(ContentDraft.id.in_(approval.draft_ids or []))
                    )
                ).scalars().all():
                    draft.status = "expired"
                expired.append(
                    {
                        "approval_id": approval.id,
                        "workflow_id": approval.workflow_id,
                        "draft_ids": approval.draft_ids or [],
                    }
                )
            await session.commit()

        for item in expired:
            await event_service.emit(
                item["workflow_id"],
                "approval.expired",
                agent="approval_gate",
                message="No human response before expiry. Publishing blocked.",
                data=item,
            )
        return expired

    async def verify_publishable(
        self,
        approval_id: str,
        workflow_id: str,
        draft_ids: list[str],
    ) -> dict[str, Any]:
        """Independent, state-free verification used by the publisher."""
        if not approval_id:
            raise ApprovalError("Publishing requires an approval_id")
        async with SessionLocal() as session:
            approval = await session.get(Approval, approval_id)
            if approval is None:
                raise ApprovalError("Approval not found")
            if approval.workflow_id != workflow_id:
                raise ApprovalError("Approval does not belong to this workflow")
            if approval.status != "approved":
                raise ApprovalError(
                    f"Approval status is '{approval.status}', expected 'approved'. Publishing blocked."
                )
            if set(approval.draft_ids or []) != set(draft_ids):
                raise ApprovalError("Approval does not cover the requested draft set")
            drafts = (
                await session.execute(
                    select(ContentDraft).where(ContentDraft.id.in_(draft_ids))
                )
            ).scalars().all()
            if len(drafts) != len(set(draft_ids)):
                raise ApprovalError("One or more drafts no longer exist")
            if any(draft.status != "approved" for draft in drafts):
                raise ApprovalError("Every draft must be approved before publishing")
            if draft_bundle_hash(list(drafts)) != approval.content_hash:
                raise ApprovalError(
                    "Approved content hash does not match current draft content. "
                    "Publishing blocked to prevent bypassing review."
                )
            already = (
                await session.execute(
                    select(Publication).where(
                        Publication.draft_id.in_(draft_ids),
                        Publication.status == "published",
                    )
                )
            ).scalars().first()
            if already:
                raise ApprovalError("One or more drafts have already been published")
            return approval_to_dict(approval)

    async def verify_draft_publishable(
        self,
        approval_id: str,
        workflow_id: str,
        draft_id: str,
    ) -> dict[str, Any]:
        """Verify a single draft against the approved bundle (state-free)."""
        async with SessionLocal() as session:
            approval = await session.get(Approval, approval_id)
            if approval is None:
                raise ApprovalError("Approval not found")
            if approval.workflow_id != workflow_id:
                raise ApprovalError("Approval does not belong to this workflow")
            if approval.status != "approved":
                raise ApprovalError(
                    f"Approval status is '{approval.status}', expected 'approved'. Publishing blocked."
                )
            draft_ids = list(approval.draft_ids or [])
            if draft_id not in draft_ids:
                raise ApprovalError("Requested draft is not part of the approved bundle")
            drafts = (
                await session.execute(
                    select(ContentDraft).where(ContentDraft.id.in_(draft_ids))
                )
            ).scalars().all()
            if len(drafts) != len(set(draft_ids)):
                raise ApprovalError("One or more approved drafts no longer exist")
            if draft_bundle_hash(list(drafts)) != approval.content_hash:
                raise ApprovalError(
                    "Approved content hash does not match current draft content. Publishing blocked."
                )
            target = next((d for d in drafts if d.id == draft_id), None)
            if target is None or target.status != "approved":
                raise ApprovalError("Draft has not been approved")
            published = (
                await session.execute(
                    select(Publication).where(
                        Publication.draft_id == draft_id,
                        Publication.status == "published",
                    )
                )
            ).scalars().first()
            if published:
                raise ApprovalError("Draft has already been published")
            return approval_to_dict(approval)


approval_service = ApprovalService()
