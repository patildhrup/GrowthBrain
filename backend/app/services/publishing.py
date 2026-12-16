from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, Protocol

import httpx
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.config import settings
from app.core.errors import ApprovalError, ToolExecutionError
from app.core.utils import as_utc, sha256_text, truncate, utcnow
from app.database.base import SessionLocal
from app.database.models import Campaign, ContentDraft, Publication
from app.services.approval import approval_service
from app.services.events import event_service

logger = logging.getLogger(__name__)


class PublishingAdapter(Protocol):
    name: str

    async def publish(self, draft: ContentDraft, *, scheduled_for: datetime | None = None) -> dict[str, Any]: ...


class FacebookPageAdapter:
    """Publishes an approved draft to a Facebook Page via the Graph API."""

    name = "facebook"

    def __init__(self) -> None:
        self.page_id = settings.resolved_facebook_page_id
        self.token = settings.resolved_facebook_page_token
        if not self.token:
            raise ToolExecutionError(
                "Live Facebook publishing requires a Page Access Token. Set "
                "FACEBOOK_PAGE_ACCESS_TOKEN (META_GRAPH_API holding a token is also "
                "accepted) in backend/.env."
            )

    async def _resolve_page(self) -> tuple[str, str]:
        """Resolve the target Page from the token when no Page id is configured."""
        if self.page_id:
            return self.page_id, self.token
        base = settings.resolved_meta_graph_base
        try:
            async with httpx.AsyncClient(timeout=settings.publish_timeout_seconds) as client:
                me = await client.get(
                    f"{base}/me",
                    params={"fields": "id,name", "access_token": self.token},
                )
                accounts = await client.get(
                    f"{base}/me/accounts",
                    params={"fields": "id,name,access_token", "access_token": self.token},
                )
        except httpx.HTTPError as exc:
            raise ToolExecutionError(f"Facebook Page discovery failed: {exc}") from exc
        if accounts.status_code < 300:
            pages = (accounts.json() or {}).get("data") or []
            if pages:
                page = pages[0]
                return str(page["id"]), str(page.get("access_token") or self.token)
        if me.status_code < 300:
            identity = me.json() or {}
            if identity.get("id"):
                return str(identity["id"]), self.token
        raise ToolExecutionError(
            "Could not resolve a Facebook Page from the configured token. Set "
            "FACEBOOK_PAGE_ID explicitly to the Page you want to publish to."
        )

    async def publish(self, draft: ContentDraft, *, scheduled_for: datetime | None = None) -> dict[str, Any]:
        page_id, token = await self._resolve_page()
        message = draft.body.strip()
        if not message:
            raise ToolExecutionError("Refusing to publish an empty Facebook post")
        if len(message) > 63_206:
            raise ToolExecutionError("Facebook post exceeds the 63206 character limit")
        link = (draft.meta or {}).get("link") or (draft.meta or {}).get("url")
        params: dict[str, Any] = {"message": message, "access_token": token}
        if link:
            params["link"] = str(link)[:2000]
        scheduled_ts = None
        if scheduled_for is not None:
            target = as_utc(scheduled_for)
            now = utcnow()
            min_ts = int(now.timestamp()) + 11 * 60  # Facebook requires >= 10 min in future
            max_ts = int(now.timestamp()) + 30 * 24 * 60 * 60  # 30 days
            scheduled_ts = max(min_ts, min(int(target.timestamp()), max_ts))
            params["published"] = "false"
            params["scheduled_publish_time"] = str(scheduled_ts)
        endpoint = f"{settings.resolved_meta_graph_base}/{page_id}/feed"
        try:
            async with httpx.AsyncClient(timeout=settings.publish_timeout_seconds) as client:
                response = await client.post(endpoint, params=params)
        except httpx.HTTPError as exc:
            raise ToolExecutionError(f"Facebook publish failed: {exc}") from exc
        if response.status_code >= 300:
            raise ToolExecutionError(
                f"Facebook publish failed (HTTP {response.status_code}): {response.text[:400]}"
            )
        try:
            payload = response.json()
        except ValueError as exc:
            raise ToolExecutionError("Facebook returned a non-JSON response") from exc
        external_id = payload.get("id") or payload.get("post_id")
        if not external_id:
            raise ToolExecutionError(f"Facebook did not return a post id: {payload}")
        result = {
            "external_id": str(external_id),
            "url": f"https://www.facebook.com/{external_id}",
            "page_id": page_id,
            "mode": "live",
            "adapter": self.name,
        }
        if scheduled_ts is not None:
            result["scheduled_publish_time"] = scheduled_ts
            result["scheduled"] = True
        return result


class LinkedInAdapter:
    name = "linkedin"

    def __init__(self) -> None:
        if not settings.linkedin_access_token or not settings.linkedin_author_urn:
            raise ToolExecutionError(
                "Live LinkedIn publishing requires LINKEDIN_ACCESS_TOKEN and LINKEDIN_AUTHOR_URN."
            )

    async def publish(self, draft: ContentDraft, *, scheduled_for: datetime | None = None) -> dict[str, Any]:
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

    async def publish(self, draft: ContentDraft, *, scheduled_for: datetime | None = None) -> dict[str, Any]:
        image_url = (draft.meta or {}).get("image_url")
        if not image_url:
            raise ToolExecutionError(
                "Instagram live publishing requires an image_url. Add one to the draft metadata."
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
    "facebook": FacebookPageAdapter,
}


class PublishingService:
    async def _adapter_for(self, draft: ContentDraft) -> PublishingAdapter:
        adapter_cls = ADAPTERS.get(draft.platform)
        if adapter_cls is None:
            supported = ", ".join(sorted(ADAPTERS))
            raise ToolExecutionError(
                f"No live publishing adapter is configured for '{draft.platform}'. "
                f"Supported live platforms: {supported}."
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
                if existing.status == "scheduled":
                    return self._publication_dict(existing)
                raise ToolExecutionError("Draft already has a publication record (duplicate blocked)")
            adapter = await self._adapter_for(draft)
            mode = "live"

            if scheduled_for and as_utc(scheduled_for) > utcnow():
                # For Facebook, send scheduled_publish_time so the post appears in
                # Facebook's native scheduler. For other adapters, queue locally.
                if adapter.name == "facebook":
                    external = await adapter.publish(draft, scheduled_for=scheduled_for)
                    publication = Publication(
                        workflow_id=workflow_id,
                        draft_id=draft_id,
                        platform=draft.platform,
                        adapter=adapter.name,
                        mode=mode,
                        external_id=external.get("external_id"),
                        status="scheduled",
                        published_at=as_utc(scheduled_for),
                        meta={
                            "approval_id": approval_id,
                            "approval_hash": approval["content_hash"],
                            "decision_by": approval.get("decided_by"),
                            "adapter_response": external,
                            "scheduled": True,
                            "scheduled_on_platform": True,
                        },
                    )
                    session.add(publication)
                    await session.commit()
                    await session.refresh(publication)
                    result = self._publication_dict(publication)
                else:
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
                            "scheduled_on_platform": False,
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

        url = ((result.get("meta") or {}).get("adapter_response") or {}).get("url")
        if result["status"] == "published":
            msg = f"Published {draft.platform} via {result['adapter']} ({result['mode']} mode)"
            if url:
                msg += f" ? {url}"
        else:
            msg = f"Scheduled {draft.platform} for {result['published_at']} via {result['adapter']}"
            if url:
                msg += f" ? {url}"
        await event_service.emit(
            workflow_id,
            "publication.completed" if result["status"] == "published" else "publication.scheduled",
            agent="publisher",
            message=msg,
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
                # Already scheduled natively on the platform (e.g. Facebook) ? the
                # platform will publish it. Just mark our record as published.
                if (publication.meta or {}).get("scheduled_on_platform"):
                    draft = await session.get(ContentDraft, publication.draft_id)
                    publication.status = "published"
                    if draft:
                        draft.status = "published"
                        draft.published_at = publication.published_at or utcnow()
                    publication.meta = {**(publication.meta or {}), "confirmed_at": utcnow().isoformat()}
                    published.append(self._publication_dict(publication))
                    continue
                approval_id = (publication.meta or {}).get("approval_id")
                draft = await session.get(ContentDraft, publication.draft_id)
                if not draft or not approval_id:
                    continue
                # Re-run the full gate, including the live content hash. A draft
                # edited after scheduling must never be published.
                try:
                    approval = await approval_service.verify_draft_publishable(
                        approval_id, publication.workflow_id, publication.draft_id
                    )
                except ApprovalError as exc:
                    publication.status = "blocked"
                    publication.meta = {
                        **(publication.meta or {}),
                        "blocked_reason": str(exc)[:400],
                    }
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
