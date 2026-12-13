from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

from sqlalchemy import desc, select

from app.core.config import settings
from app.core.utils import canonicalize_url, sha256_text, truncate, utcnow
from app.database.base import SessionLocal
from app.database.models import ResearchSource

logger = logging.getLogger(__name__)


class ResearchCacheService:
    """Cross-workflow source deduplication.

    A URL alone is not proof that content is unchanged, so freshness requires
    canonical URL **and** content hash plus a fetched-at timestamp. Sources
    without a full-page hash use a snippet hash and are flagged accordingly.
    """

    async def reuse_cached(self, url: str) -> dict[str, Any] | None:
        canonical = canonicalize_url(url)
        cutoff = utcnow() - timedelta(hours=settings.research_cache_ttl_hours)
        async with SessionLocal() as session:
            row = (
                await session.execute(
                    select(ResearchSource)
                    .where(
                        ResearchSource.canonical_url == canonical,
                        ResearchSource.fetched_at >= cutoff,
                    )
                    .order_by(desc(ResearchSource.fetched_at))
                )
            ).scalars().first()
            if row is None:
                return None
            return {
                "url": row.url,
                "canonical_url": row.canonical_url,
                "title": row.title,
                "snippet": row.snippet,
                "content_hash": row.content_hash,
                "source_type": row.source_type,
                "is_verified": row.is_verified,
                "is_mock": row.is_mock,
                "fetched_at": row.fetched_at.isoformat(),
                "cache_hit": True,
            }

    async def register(
        self,
        *,
        workflow_id: str,
        agent: str,
        url: str,
        title: str | None = None,
        snippet: str | None = None,
        content_hash: str | None = None,
        source_type: str = "web",
        is_verified: bool = False,
        is_mock: bool = False,
        published_at: Any = None,
        meta: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        canonical = canonicalize_url(url)
        content_hash = content_hash or sha256_text(f"{canonical}|{title}|{snippet}")
        meta = {**(meta or {}), "hash_kind": "page" if content_hash != sha256_text(f"{canonical}|{title}|{snippet}") else "snippet"}
        async with SessionLocal() as session:
            existing = (
                await session.execute(
                    select(ResearchSource).where(
                        ResearchSource.workflow_id == workflow_id,
                        ResearchSource.canonical_url == canonical,
                        ResearchSource.content_hash == content_hash,
                    )
                )
            ).scalars().first()
            if existing:
                existing.fetched_at = utcnow()
                row = existing
            else:
                row = ResearchSource(
                    workflow_id=workflow_id,
                    agent=agent,
                    url=url,
                    canonical_url=canonical,
                    title=truncate(title, 600),
                    snippet=truncate(snippet, 1500),
                    content_hash=content_hash,
                    source_type=source_type,
                    is_verified=is_verified,
                    is_mock=is_mock,
                    published_at=published_at if hasattr(published_at, "year") else None,
                    meta=meta,
                )
                session.add(row)
            await session.commit()
            await session.refresh(row)
            return {
                "id": row.id,
                "url": row.url,
                "canonical_url": row.canonical_url,
                "title": row.title,
                "snippet": row.snippet,
                "content_hash": row.content_hash,
                "source_type": row.source_type,
                "is_verified": row.is_verified,
                "is_mock": row.is_mock,
                "fetched_at": row.fetched_at.isoformat(),
                "cache_hit": False,
            }

    async def for_workflow(self, workflow_id: str) -> list[dict[str, Any]]:
        async with SessionLocal() as session:
            rows = (
                await session.execute(
                    select(ResearchSource)
                    .where(ResearchSource.workflow_id == workflow_id)
                    .order_by(ResearchSource.fetched_at)
                )
            ).scalars().all()
        return [
            {
                "id": row.id,
                "url": row.url,
                "canonical_url": row.canonical_url,
                "title": row.title,
                "snippet": row.snippet,
                "content_hash": row.content_hash,
                "source_type": row.source_type,
                "is_verified": row.is_verified,
                "is_mock": row.is_mock,
                "fetched_at": row.fetched_at.isoformat(),
                "agent": row.agent,
            }
            for row in rows
        ]


research_cache = ResearchCacheService()
