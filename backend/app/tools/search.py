from __future__ import annotations

import asyncio
import hashlib
import logging
import random
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import quote_plus

import httpx

from app.core.config import settings
from app.core.errors import ToolExecutionError

logger = logging.getLogger(__name__)


@dataclass
class SearchResult:
    title: str
    url: str
    snippet: str
    source: str = "web"
    published_at: str | None = None
    is_mock: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "url": self.url,
            "snippet": self.snippet,
            "source": self.source,
            "published_at": self.published_at,
            "is_mock": self.is_mock,
        }


class MockSearchAdapter:
    """Clearly labelled synthetic search results for offline development."""

    name = "mock"

    def search(self, query: str, max_results: int) -> tuple[list[SearchResult], bool]:
        seed = int(hashlib.sha256(query.encode()).hexdigest()[:8], 16)
        rng = random.Random(seed)
        slug = quote_plus(query.strip().replace(" ", "-").lower())[:60]
        domains = [
            ("Market Signals", "https://example.com/research"),
            ("Practitioner Notes", "https://example.org/insights"),
            ("Open Source Radar", "https://example.net/oss"),
            ("Buyer Guide", "https://example.com/guides"),
            ("Community Thread", "https://example.org/community"),
        ]
        angles = [
            f"Landscape scan for “{query}”: consolidation, pricing pressure and buyer expectations.",
            f"How practitioners evaluate {query} in 2026, including common failure modes.",
            f"Adoption signals and repository activity related to {query}.",
            f"A buyer-focused comparison framework for {query}",
            f"Community discussion: what teams wish vendors handled better in {query}.",
        ]
        results: list[SearchResult] = []
        for idx in range(min(max_results, len(domains))):
            label, base = domains[idx]
            results.append(
                SearchResult(
                    title=f"{label}: {query[:90]}",
                    url=f"{base}/{slug}-{idx + 1}",
                    snippet=angles[idx],
                    source=f"mock:{label.lower().replace(' ', '-')}",
                    published_at=(datetime.now(UTC) - timedelta(days=rng.randint(3, 120))).date().isoformat(),
                    is_mock=True,
                )
            )
        return results, True


class SearxngAdapter:
    name = "searxng"

    async def search(self, query: str, max_results: int) -> tuple[list[SearchResult], bool]:
        url = settings.searxng_base_url.rstrip("/") + "/search"
        async with httpx.AsyncClient(timeout=settings.search_timeout_seconds) as client:
            response = await client.get(
                url,
                params={"q": query, "format": "json", "categories": "general"},
                headers={"User-Agent": "GrowthBrain/1.0 (+research)"},
            )
            response.raise_for_status()
            payload = response.json()
        results = []
        for item in (payload.get("results") or [])[:max_results]:
            if not item.get("url"):
                continue
            results.append(
                SearchResult(
                    title=str(item.get("title") or item["url"]),
                    url=str(item["url"]),
                    snippet=str(item.get("content") or "")[:1200],
                    source=str(item.get("engine") or "searxng"),
                    published_at=item.get("publishedDate"),
                )
            )
        return results, False


class TavilyAdapter:
    name = "tavily"

    async def search(self, query: str, max_results: int) -> tuple[list[SearchResult], bool]:
        if not settings.tavily_api_key:
            raise ToolExecutionError("SEARCH_PROVIDER=tavily requires TAVILY_API_KEY")
        async with httpx.AsyncClient(timeout=settings.search_timeout_seconds) as client:
            response = await client.post(
                "https://api.tavily.com/search",
                json={
                    "api_key": settings.tavily_api_key,
                    "query": query,
                    "max_results": max_results,
                    "search_depth": "advanced",
                    "include_answer": False,
                },
            )
            response.raise_for_status()
            payload = response.json()
        results = [
            SearchResult(
                title=str(item.get("title") or item.get("url")),
                url=str(item.get("url")),
                snippet=str(item.get("content") or "")[:1200],
                source="tavily",
                published_at=item.get("published_date"),
            )
            for item in (payload.get("results") or [])[:max_results]
            if item.get("url")
        ]
        return results, False


class FirecrawlSearchAdapter:
    """Web search through Firecrawl's SDK (useful when Tavily is unavailable)."""

    name = "firecrawl"

    async def search(self, query: str, max_results: int) -> tuple[list[SearchResult], bool]:
        if not settings.firecrawl_api_key:
            raise ToolExecutionError("SEARCH_PROVIDER=firecrawl requires FIRECRAWL_API_KEY")
        try:
            from firecrawl import FirecrawlApp
        except ImportError as exc:  # pragma: no cover - dependency is pinned
            raise ToolExecutionError("firecrawl-py is not installed") from exc
        client = FirecrawlApp(
            api_key=settings.firecrawl_api_key,
            api_url=settings.firecrawl_api_url,
        )
        response = await asyncio.to_thread(client.search, query, limit=max_results)
        results = [
            SearchResult(
                title=str(item.title or item.url),
                url=str(item.url),
                snippet=str(item.description or "")[:1200],
                source="firecrawl",
            )
            for item in (response.web or [])[:max_results]
            if item.url
        ]
        return results, False


class SearchService:
    """Configurable search adapter with an optional Firecrawl fallback."""

    def __init__(self) -> None:
        self.provider = settings.search_provider
        self._adapter = {
            "mock": MockSearchAdapter(),
            "searxng": SearxngAdapter(),
            "tavily": TavilyAdapter(),
            "firecrawl": FirecrawlSearchAdapter(),
        }[self.provider]

    async def search(self, query: str, max_results: int = 6) -> tuple[list[SearchResult], bool]:
        if settings.mock_external_apis or self.provider == "mock":
            return MockSearchAdapter().search(query, max_results)
        primary_error: Exception | None = None
        try:
            return await self._adapter.search(query, max_results)  # type: ignore[attr-defined]
        except (httpx.HTTPError, ToolExecutionError, ValueError, KeyError) as exc:
            primary_error = exc
            logger.warning("Search provider '%s' failed: %s", self.provider, exc)
        if settings.firecrawl_api_key and self.provider != "firecrawl":
            try:
                return await FirecrawlSearchAdapter().search(query, max_results)
            except Exception as exc:  # noqa: BLE001 - fallback should not crash a run
                raise ToolExecutionError(
                    f"Search providers '{self.provider}' and 'firecrawl' both failed: "
                    f"{primary_error}; {exc}"
                ) from exc
        if isinstance(primary_error, httpx.HTTPStatusError):
            raise ToolExecutionError(
                f"Search provider '{self.provider}' returned HTTP "
                f"{primary_error.response.status_code}"
            ) from primary_error
        if isinstance(primary_error, httpx.HTTPError):
            raise ToolExecutionError(
                f"Search provider '{self.provider}' is unreachable: {primary_error}"
            ) from primary_error
        raise ToolExecutionError(
            f"Search provider '{self.provider}' failed: {primary_error}"
        ) from primary_error


search_service = SearchService()
