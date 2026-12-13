from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime, timedelta
from typing import Any

import feedparser
import httpx
from pydantic import BaseModel, Field, HttpUrl

from app.core.config import settings
from app.core.errors import ToolExecutionError
from app.tools.base import ToolContext, ToolDefinition, ToolRegistry, ToolResult
from app.tools.permissions import RESEARCH_AGENTS
from app.tools.web import USER_AGENT, assert_public_url

logger = logging.getLogger(__name__)


class RssInput(BaseModel):
    feed_url: HttpUrl | None = Field(default=None, description="Optional single feed; defaults to configured feeds")
    max_items: int = Field(default=10, ge=1, le=30)
    keywords: list[str] = Field(default_factory=list, description="Case-insensitive filter terms")


def _mock_items(max_items: int) -> list[dict[str, Any]]:
    now = datetime.now(UTC)
    return [
        {
            "title": f"Mock industry signal #{idx + 1}",
            "url": f"https://example.com/feed/mock-signal-{idx + 1}",
            "summary": "Synthetic RSS item generated for offline development; not a real article.",
            "published_at": (now - timedelta(days=idx)).isoformat(),
            "source": "mock-rss",
            "is_mock": True,
        }
        for idx in range(min(max_items, 6))
    ]


async def _read_feed(feed_url: str, max_items: int, keywords: list[str]) -> list[dict[str, Any]]:
    await assert_public_url(feed_url)
    async with httpx.AsyncClient(
        timeout=settings.fetch_timeout_seconds,
        headers={"User-Agent": USER_AGENT, "Accept": "application/rss+xml,application/xml,text/xml"},
        follow_redirects=True,
    ) as client:
        response = await client.get(feed_url)
        response.raise_for_status()
        payload = response.content
    parsed = await asyncio.to_thread(feedparser.parse, payload)
    items: list[dict[str, Any]] = []
    for entry in parsed.entries[: max_items * 3]:
        title = str(entry.get("title") or "").strip()
        link = str(entry.get("link") or "").strip()
        if not title or not link:
            continue
        summary = str(entry.get("summary") or entry.get("description") or "")
        haystack = f"{title} {summary}".lower()
        if keywords and not any(keyword.lower() in haystack for keyword in keywords):
            continue
        items.append(
            {
                "title": title[:400],
                "url": link,
                "summary": summary[:800],
                "published_at": entry.get("published") or entry.get("updated"),
                "source": parsed.feed.get("title", feed_url) if getattr(parsed, "feed", None) else feed_url,
                "is_mock": False,
            }
        )
        if len(items) >= max_items:
            break
    return items


async def _read_rss(args: BaseModel, ctx: ToolContext) -> ToolResult:
    payload = args  # type: RssInput
    if settings.mock_external_apis:
        items = _mock_items(payload.max_items)
        return ToolResult(
            data={"feeds": [], "is_mock": True, "items": items},
            preview=f"{len(items)} mock RSS items",
            is_mock=True,
        )
    feeds = [str(payload.feed_url)] if payload.feed_url else settings.rss_feed_list
    all_items: list[dict[str, Any]] = []
    errors: list[str] = []
    for feed in feeds[:3]:
        try:
            all_items.extend(await _read_feed(feed, payload.max_items, payload.keywords))
        except Exception as exc:  # one bad feed should not fail the whole read
            errors.append(f"{feed}: {exc}")
            logger.warning("RSS feed failed (%s): %s", feed, exc)
    if not all_items and errors:
        raise ToolExecutionError("All RSS feeds failed: " + "; ".join(errors[:2]))
    # De-duplicate by URL and keep newest first when dates are parseable.
    seen: set[str] = set()
    unique = []
    for item in all_items:
        if item["url"] in seen:
            continue
        seen.add(item["url"])
        unique.append(item)
    return ToolResult(
        data={"feeds": feeds[:3], "is_mock": False, "items": unique[: payload.max_items], "errors": errors},
        preview=f"{len(unique)} RSS item(s) from {len(feeds[:3])} feed(s)",
    )


def register_rss_tools(registry: ToolRegistry) -> None:
    registry.register(
        ToolDefinition(
            name="rss_read",
            description=(
                "Read configured (or supplied) RSS feeds and return recent items, optionally "
                "filtered by keywords. Useful for recency and market signals."
            ),
            input_schema=RssInput,
            executor=_read_rss,
            permissions=RESEARCH_AGENTS,
            category="research",
            timeout_seconds=settings.fetch_timeout_seconds + 10,
        )
    )
