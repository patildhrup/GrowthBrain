from __future__ import annotations

import hashlib
import logging
from datetime import UTC, datetime
from datetime import timedelta
from typing import Any, Protocol

import httpx
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.config import settings
from app.core.errors import ApprovalError, ToolExecutionError
from app.core.utils import as_utc, sha256_text, truncate, utcnow
from app.database.base import SessionLocal
from app.database.models import Approval, Campaign, ContentDraft, Publication
from app.services.approval import approval_service
from app.services.events import event_service

logger = logging.getLogger(__name__)


class PublishingAdapter(Protocol):
    name: str

    async def publish(self, draft: ContentDraft) -> dict[str, Any]: ...


class MockPublishingAdapter:
    """Development adapter. Clearly labelled everywhere it is used."""

    name = "mock"

    async def publish(self, draft: ContentDraft) -> dict[str, Any]:
        digest = hashlib.sha256(draft.id.encode()).hexdigest()[:12]
        return {
            "external_id": f"mock-{draft.platform}-{digest}",
            "url": f"https://mock.social/{draft.platform}/{digest}",
            "mode": "mock",
            "adapter": self.name,
            "note": "Mock publish — no external platform was contacted.",
        }


class LinkedInAdapter:
    name = "linkedin"

    def __init__(self) -> None:
        if not settings.linkedin_access_token or not settings.linkedin_author_urn:
            raise ToolExecutionError(
                "Live LinkedIn publishing requires LINKEDIN_ACCESS_TOKEN and LINKEDIN_AUTHOR_URN."
            )

    async def publish(self, draft: ContentDraft) -> dict[str, Any]:
        text = draft.body.strip()
        if len(text) > 3000:
            raise ToolExecutionError("LinkedIn post exceeds the 3000 character limit")
        payload = {
            "author": settings.linkedin_author_urn,
            "lifecycleState": "PUBLISHED",
            "specificContent": {
                "com.linkedin.ugc.ShareContent": {
                    "shareCommentary": {"text": text},
                    "shareMediaCategory": "NONE",
                }
            },
            "visibility": {
                "com.linkedin.ugc.MemberNetworkVisibility": "PUBLIC",
            },
        }
        async with httpx.AsyncClient(timeout=settings.publish_timeout_seconds) as client:
            response = await client.post(
                "https://api.linkedin.com/v2/ugcPosts",
                headers={
                    "Authorization": f"Bearer {settings.linkedin_access_token}",
                    "X-Restli-Protocol-Version": "2.0.0",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
        if response.status_code >= 300:
            raise ToolExecutionError(
                f"LinkedIn publish failed (HTTP {response.status_code}): {response.text[:400]}"
            )
        external_id = response.headers.get("x-restli-id") or response.json().get("id")
        return {"external_id": external_id, "mode": "live", "adapter": self.name}


class InstagramAdapter:
    name = "instagram"

    def __init__(self) -> None:
        if not settings.instagram_access_token or not settings.instagram_account_id:
            raise ToolExecutionError(
                "Live Instagram publishing requires INSTAGRAM_ACCESS_TOKEN and INSTAGRAM_ACCOUNT_ID."
            )

    async def publish(self, draft: ContentDraft) -> dict[str, Any]:
        image_url = (draft.meta or {}).get("image_url")
        if not image_url:
            raise ToolExecutionError(
                "Instagram live publishing requires an image_url. Add one to the draft metadata "
                "or use the labelled mock publishing adapter."
            )
        caption = draft.body.strip()
        if len(caption) > 2200:
            raise ToolExecutionError("Instagram caption exceeds the 2200 character limit")
        base = f"https://graph.facebook.com/v21.0/{settings.instagram_account_id}"
        async with httpx.AsyncClient(timeout=settings.publish_timeout_seconds) as client:
            container = await client.post(
                f"{base}/media",
                params={
                    "image_url": image_url,
                    "caption": caption,
                    "access_token": settings.instagram_access_token,
                },
            )
            container.raise_for_status()
            creation_id = container.json().get("id")
            if not creation_id:
                raise ToolExecutionError("Instagram did not return a media container id")
            publish = await client.post(
                f"{base}/media_publish",
                params={"creation_id": creation_id, "access_token": settings.instagram_access_token},
            )
            publish.raise_for_status()
            return {
                "external_id": publish.json().get("id"),
                "mode": "live",
                "adapter": self.name,
            }


ADAPTERS: dict[str, type] = {
    "linkedin": LinkedInAdapter,
    "instagram": InstagramAdapter,
}


class PublishingService:
    async def _adapter_for(self, draft: ContentDraft) -> PublishingAdapter:
        if settings.publishing_mode == "mock":
            return MockPublishingAdapter()
        adapter_cls = ADAPTERS.get(draft.platform)
        if adapter_cls is None:
            raise ToolExecutionError(
                f"No live publishing adapter is configured for '{draft.platform}'. "
                "Supported live platforms: LinkedIn, Instagram. Use PUBLISHING_MODE=mock for "
                "clearly-labelled development publishing."
            )
        return adapter_cls()  # type: ignore[return-value]

    async def publish_draft(
        self,
        *,
        workflow_id: str,
        approval_id: str,
        draft_id: str,
        scheduled_for: datetime | None = None,
        actor: str = "publisher",
    ) -> dict[str, Any]:
        # Independent gate — never trust the caller or graph state.
        approval = await approval_service.verify_draft_publishable(
            approval_id, workflow_id, draft_id
        )
        async with SessionLocal() as session:
            draft = await session.get(ContentDraft, draft_id)
            if draft is None:
                raise ToolExecutionError("Draft not found")
            if draft.workflow_id != workflow_id:
                raise ToolExecutionError("Draft does not belong to this workflow")
            existing = (
                await session.execute(select(Publication).where(Publication.draft_id == draft_id))
            ).scalars().first()
            if existing:
                if existing.status == "scheduled" and scheduled_for:
                    return self._publication_dict(existing)
                raise ToolExecutionError("Draft already has a publication record (duplicate blocked)")
            adapter = await self._adapter_for(draft)
            mode = "mock" if isinstance(adapter, MockPublishingAdapter) else "live"

            if scheduled_for and as_utc(scheduled_for) > utcnow():
                publication = Publication(
                    workflow_id=workflow_id,
                    draft_id=draft_id,
                    platform=draft.platform,
                    adapter=adapter.name,
                    mode=mode,
                    status="scheduled",
                    published_at=as_utc(scheduled_for),
                    meta={
                        "approval_id": approval_id,
                        "approval_hash": approval["content_hash"],
                        "decision_by": approval.get("decided_by"),
                        "scheduled": True,
                    },
                )
                session.add(publication)
                await session.commit()
                await session.refresh(publication)
                result = self._publication_dict(publication)
            else:
                external = await adapter.publish(draft)
                publication = Publication(
                    workflow_id=workflow_id,
                    draft_id=draft_id,
                    platform=draft.platform,
                    adapter=adapter.name,
                    mode=mode,
                    external_id=external.get("external_id"),
                    status="published",
                    published_at=utcnow(),
                    meta={
                        "approval_id": approval_id,
                        "approval_hash": approval["content_hash"],
                        "decision_by": approval.get("decided_by"),
                        "adapter_response": external,
                        "scheduled": False,
                    },
                )
                session.add(publication)
                draft.status = "published"
                draft.published_at = utcnow()
                campaign = (
                    await session.get(Campaign, draft.campaign_id) if draft.campaign_id else None
                )
                if campaign:
                    remaining = (
                        await session.execute(
                            select(ContentDraft).where(
                                ContentDraft.workflow_id == workflow_id,
                                ContentDraft.status.in_(["approved", "awaiting_approval"]),
                            )
                        )
                    ).scalars().all()
                    campaign.status = "published" if not remaining else "publishing"
                try:
                    await session.commit()
                except IntegrityError as exc:
                    await session.rollback()
                    raise ToolExecutionError("Duplicate publication blocked by database constraint") from exc
                await session.refresh(publication)
                result = self._publication_dict(publication)

        await event_service.emit(
            workflow_id,
            "publication.completed" if result["status"] == "published" else "publication.scheduled",
            agent="publisher",
            message=(
                f"Published {draft.platform} via {result['adapter']} ({result['mode']} mode)"
                if result["status"] == "published"
                else f"Scheduled {draft.platform} for {result['published_at']}"
            ),
            data=result,
        )
        return result

    async def publish_scheduled_due(self) -> list[dict[str, Any]]:
        """Publish queued posts whose scheduled time has arrived.

        Approval is re-verified at execution time, so a revoked/expired approval
        still blocks the queue.
        """
        now = utcnow()
        published: list[dict[str, Any]] = []
        async with SessionLocal() as session:
            rows = (
                await session.execute(
                    select(Publication).where(
                        Publication.status == "scheduled",
                        Publication.published_at <= now,
                    )
                )
            ).scalars().all()
            for publication in rows:
                approval_id = (publication.meta or {}).get("approval_id")
                draft = await session.get(ContentDraft, publication.draft_id)
                if not draft or not approval_id:
                    continue
                approval = await session.get(Approval, approval_id)
                if not approval or approval.status != "approved":
                    publication.status = "blocked"
                    publication.meta = {**(publication.meta or {}), "blocked_reason": "approval not valid"}
                    continue
                adapter = await self._adapter_for(draft)
                try:
                    external = await adapter.publish(draft)
                except Exception as exc:  # keep the scheduled row for retry/visibility
                    publication.status = "failed"
                    publication.meta = {**(publication.meta or {}), "error": str(exc)[:500]}
                    continue
                publication.status = "published"
                publication.published_at = utcnow()
                publication.external_id = external.get("external_id")
                publication.meta = {**(publication.meta or {}), "adapter_response": external}
                draft.status = "published"
                draft.published_at = utcnow()
                published.append(self._publication_dict(publication))
            await session.commit()

        for item in published:
            await event_service.emit(
                item["workflow_id"],
                "publication.completed",
                agent="publisher",
                message=f"Published scheduled {item['platform']} post",
                data=item,
            )
        return published

    @staticmethod
    def _publication_dict(publication: Publication) -> dict[str, Any]:
        return {
            "id": publication.id,
            "workflow_id": publication.workflow_id,
            "draft_id": publication.draft_id,
            "platform": publication.platform,
            "adapter": publication.adapter,
            "mode": publication.mode,
            "external_id": publication.external_id,
            "status": publication.status,
            "published_at": publication.published_at.isoformat()
            if publication.published_at
            else None,
            "meta": publication.meta or {},
        }


publishing_service = PublishingService()
