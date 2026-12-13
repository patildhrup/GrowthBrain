from __future__ import annotations

import logging
import re
from typing import Any
from urllib.parse import urlparse

from app.agents.base import AgentContext
from app.memory.research_cache import research_cache

logger = logging.getLogger(__name__)


def keywords_from(text: str, limit: int = 6) -> list[str]:
    tokens = re.findall(r"[A-Za-z][A-Za-z0-9+#.-]{3,}", text or "")
    seen: set[str] = set()
    out = []
    for token in tokens:
        key = token.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(token)
        if len(out) >= limit:
            break
    return out


def extract_sources(tool_payloads: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Flatten sources from search/RSS/GitHub tool payloads."""
    sources: list[dict[str, Any]] = []
    for payload in tool_payloads:
        if not isinstance(payload, dict):
            continue
        for item in payload.get("results") or []:
            if item.get("url"):
                sources.append(
                    {
                        "url": str(item["url"]),
                        "title": str(item.get("title") or ""),
                        "snippet": str(item.get("snippet") or ""),
                        "published_at": item.get("published_at"),
                        "source_type": "web",
                        "is_mock": bool(item.get("is_mock")),
                        "is_verified": False,
                    }
                )
        for item in payload.get("items") or []:
            if item.get("url"):
                sources.append(
                    {
                        "url": str(item["url"]),
                        "title": str(item.get("title") or ""),
                        "snippet": str(item.get("summary") or item.get("snippet") or ""),
                        "published_at": item.get("published_at"),
                        "source_type": "rss",
                        "is_mock": bool(item.get("is_mock")),
                        "is_verified": False,
                    }
                )
        for repo in payload.get("repositories") or []:
            if repo.get("html_url"):
                sources.append(
                    {
                        "url": str(repo["html_url"]),
                        "title": str(repo.get("full_name") or ""),
                        "snippet": (
                            f"{repo.get('description') or ''} · {repo.get('stars', 0)} stars · "
                            f"license {repo.get('license') or 'unknown'} · updated {str(repo.get('updated_at'))[:10]}"
                        ),
                        "published_at": repo.get("updated_at"),
                        "source_type": "github",
                        "is_mock": bool(repo.get("is_mock")),
                        "is_verified": not bool(repo.get("is_mock")),
                    }
                )
        for query in payload.get("queries") or []:
            for item in query.get("results") or []:
                if item.get("url"):
                    sources.append(
                        {
                            "url": str(item["url"]),
                            "title": str(item.get("title") or ""),
                            "snippet": str(item.get("snippet") or ""),
                            "published_at": item.get("published_at"),
                            "source_type": "web",
                            "is_mock": bool(item.get("is_mock")),
                            "is_verified": False,
                        }
                    )
        if payload.get("url") and payload.get("title"):
            sources.append(
                {
                    "url": str(payload["url"]),
                    "title": str(payload["title"]),
                    "snippet": str(payload.get("description") or "")[:800],
                    "published_at": payload.get("published_at"),
                    "source_type": "page",
                    "is_mock": bool(payload.get("is_mock")),
                    "is_verified": not bool(payload.get("is_mock")),
                    "content_hash": payload.get("content_hash"),
                }
            )
    deduped: dict[str, dict[str, Any]] = {}
    for source in sources:
        key = source["url"]
        if key not in deduped:
            deduped[key] = source
        else:
            deduped[key]["is_verified"] = deduped[key].get("is_verified") or source.get("is_verified")
            if not deduped[key].get("content_hash") and source.get("content_hash"):
                deduped[key]["content_hash"] = source["content_hash"]
    return list(deduped.values())


async def register_sources(ctx: AgentContext, sources: list[dict[str, Any]]) -> list[dict[str, Any]]:
    registered = []
    for source in sources[:20]:
        try:
            cached = await research_cache.reuse_cached(source["url"])
            record = await research_cache.register(
                workflow_id=ctx.workflow_id,
                agent=ctx.agent,
                url=source["url"],
                title=source.get("title"),
                snippet=source.get("snippet"),
                content_hash=source.get("content_hash"),
                source_type=source.get("source_type", "web"),
                is_verified=bool(source.get("is_verified")) and not source.get("is_mock"),
                is_mock=bool(source.get("is_mock")),
                published_at=None,
                meta={"reused_from_cache": bool(cached), "domain": urlparse(source["url"]).netloc},
            )
            record["reused"] = bool(cached)
            registered.append(record)
        except Exception as exc:  # a bad URL should never fail research
            logger.debug("source registration failed for %s: %s", source.get("url"), exc)
    return registered


def sources_for_prompt(sources: list[dict[str, Any]], limit: int = 12) -> list[dict[str, Any]]:
    return [
        {
            "url": item.get("url"),
            "title": item.get("title"),
            "snippet": (item.get("snippet") or "")[:500],
            "source_type": item.get("source_type"),
            "is_mock": item.get("is_mock"),
        }
        for item in sources[:limit]
    ]


def tool_payload_summary(payloads: dict[str, Any], limit: int = 10) -> dict[str, Any]:
    """Compact tool results safe to embed in prompts."""
    summary: dict[str, Any] = {}
    for name, data in payloads.items():
        if isinstance(data, dict):
            results = data.get("results") or data.get("items") or data.get("repositories") or []
            summary[name] = {
                "is_mock": data.get("is_mock"),
                "items": results[:limit],
            }
        else:
            summary[name] = data
    return summary


def build_source_markdown(sources: list[Any]) -> str:
    if not sources:
        return "_No sources collected._"
    lines = []
    for index, source in enumerate(sources, 1):
        if hasattr(source, "model_dump"):
            source = source.model_dump(mode="json")
        if not isinstance(source, dict):
            source = {"url": str(source)}
        tag = " _(mock)_" if source.get("is_mock") else ""
        lines.append(f"{index}. [{source.get('title') or source.get('url')}]({source.get('url')}){tag}")
    return "\n".join(lines)
