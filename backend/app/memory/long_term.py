from __future__ import annotations

import logging
import math
import re
from datetime import timedelta
from typing import Any

from sqlalchemy import desc, or_, select

from app.core.config import settings
from app.core.utils import as_utc, sha256_text, truncate, utcnow
from app.database.base import SessionLocal
from app.database.models import LongTermMemory

logger = logging.getLogger(__name__)

STOPWORDS = {
    "the", "a", "an", "and", "or", "for", "to", "of", "in", "on", "with", "how",
    "what", "why", "is", "are", "should", "could", "would", "we", "our", "your",
    "about", "from", "that", "this", "it", "as", "at", "by", "be", "can", "do",
}


def _tokens(text: str) -> set[str]:
    return {
        token
        for token in re.findall(r"[a-z0-9][a-z0-9+#.-]{1,}", (text or "").lower())
        if token not in STOPWORDS and len(token) > 1
    }


class LongTermMemoryService:
    """Durable cross-workflow memory.

    Retrieval is lexical + recency weighted by default. If ChromaDB is enabled
    (optional extra), a semantic index can be layered on without changing the
    call sites. The SQL table remains the source of truth.
    """

    async def store(
        self,
        *,
        user_id: str,
        namespace: str,
        kind: str,
        key: str,
        content: str,
        brand_profile_id: str | None = None,
        meta: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        content_hash = sha256_text(f"{namespace}|{kind}|{key}|{content}")
        meta = meta or {}
        async with SessionLocal() as session:
            existing = (
                await session.execute(
                    select(LongTermMemory).where(
                        LongTermMemory.user_id == user_id,
                        LongTermMemory.namespace == namespace,
                        LongTermMemory.kind == kind,
                        LongTermMemory.key == key,
                    )
                )
            ).scalars().first()
            if existing:
                if existing.content_hash != content_hash:
                    existing.content = content
                    existing.content_hash = content_hash
                    existing.meta = {**(existing.meta or {}), **meta}
                    existing.updated_at = utcnow()
                memory = existing
            else:
                memory = LongTermMemory(
                    user_id=user_id,
                    brand_profile_id=brand_profile_id,
                    namespace=namespace,
                    kind=kind,
                    key=key[:500],
                    content=content,
                    content_hash=content_hash,
                    meta=meta,
                )
                session.add(memory)
            await session.commit()
            await session.refresh(memory)
            return {
                "id": memory.id,
                "kind": memory.kind,
                "key": memory.key,
                "content": memory.content,
                "created_at": memory.created_at.isoformat(),
            }

    async def retrieve(
        self,
        *,
        user_id: str,
        query: str,
        namespace: str | None = None,
        kinds: list[str] | None = None,
        top_k: int | None = None,
        brand_profile_id: str | None = None,
    ) -> list[dict[str, Any]]:
        top_k = top_k or settings.memory_top_k
        cutoff = utcnow() - timedelta(days=settings.memory_retention_days)
        async with SessionLocal() as session:
            stmt = select(LongTermMemory).where(
                LongTermMemory.user_id == user_id,
                LongTermMemory.updated_at >= cutoff,
            )
            if namespace:
                stmt = stmt.where(LongTermMemory.namespace == namespace)
            if kinds:
                stmt = stmt.where(LongTermMemory.kind.in_(kinds))
            if brand_profile_id:
                stmt = stmt.where(
                    or_(
                        LongTermMemory.brand_profile_id == brand_profile_id,
                        LongTermMemory.brand_profile_id.is_(None),
                    )
                )
            rows = (
                await session.execute(stmt.order_by(desc(LongTermMemory.updated_at)).limit(300))
            ).scalars().all()

        query_tokens = _tokens(query)
        now = utcnow()
        scored: list[tuple[float, LongTermMemory]] = []
        for row in rows:
            doc_tokens = _tokens(f"{row.key} {row.content}")
            if not query_tokens or not doc_tokens:
                overlap = 0.0
            else:
                overlap = len(query_tokens & doc_tokens) / math.sqrt(len(query_tokens) * len(doc_tokens))
            age_days = max(
                (now - (as_utc(row.updated_at) or now)).total_seconds() / 86400, 0
            )
            recency = 1.0 / (1.0 + age_days / 30.0)
            # Brand voice / audience are foundational context; give them a floor.
            foundational = 0.18 if row.kind in ("brand_voice", "audience", "preference") else 0.0
            score = overlap * 0.75 + recency * 0.25 + foundational
            scored.append((score, row))
        scored.sort(key=lambda item: item[0], reverse=True)
        selected = scored[:top_k]
        return [
            {
                "id": row.id,
                "namespace": row.namespace,
                "kind": row.kind,
                "key": row.key,
                "content": row.content,
                "meta": row.meta or {},
                "score": round(score, 3),
                "updated_at": row.updated_at.isoformat(),
            }
            for score, row in selected
        ]

    async def store_brand_facts(
        self,
        *,
        user_id: str,
        brand_profile_id: str | None,
        brand_voice: str,
        target_audience: str,
        product_name: str,
        product_description: str,
    ) -> None:
        common = {"brand_profile_id": brand_profile_id, "namespace": "marketing"}
        await self.store(
            user_id=user_id,
            kind="brand_voice",
            key=f"brand_voice:{product_name}",
            content=f"Brand voice for {product_name}: {brand_voice}",
            meta={"source": "marketing_brief"},
            **common,
        )
        await self.store(
            user_id=user_id,
            kind="audience",
            key=f"audience:{product_name}",
            content=f"Primary audience for {product_name}: {target_audience}",
            meta={"source": "marketing_brief"},
            **common,
        )
        await self.store(
            user_id=user_id,
            kind="product_context",
            key=f"product:{product_name}",
            content=f"{product_name}: {truncate(product_description, 900)}",
            meta={"source": "marketing_brief"},
            **common,
        )

    async def stats(self, user_id: str) -> dict[str, int]:
        from sqlalchemy import func

        async with SessionLocal() as session:
            total = (
                await session.execute(
                    select(func.count(LongTermMemory.id)).where(LongTermMemory.user_id == user_id)
                )
            ).scalar_one()
        return {"total": int(total or 0)}


long_term_memory = LongTermMemoryService()
