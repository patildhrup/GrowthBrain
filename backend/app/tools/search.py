from __future__ import annotations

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


class SearchService:
    """Configurable search adapter. Default is the labelled mock adapter."""

    def __init__(self) -> None:
        self.provider = settings.search_provider
        self._adapter = {
            "mock": MockSearchAdapter(),
            "searxng": SearxngAdapter(),
            "tavily": TavilyAdapter(),
        }[self.provider]

    async def search(self, query: str, max_results: int = 6) -> tuple[list[SearchResult], bool]:
        if settings.mock_external_apis:
            return MockSearchAdapter().search(query, max_results)
        try:
            if self.provider == "mock":
                return MockSearchAdapter().search(query, max_results)
            return await self._adapter.search(query, max_results)  # type: ignore[attr-defined]
        except httpx.HTTPStatusError as exc:
            raise ToolExecutionError(
                f"Search provider '{self.provider}' returned HTTP {exc.response.status_code}"
            ) from exc
        except httpx.HTTPError as exc:
            raise ToolExecutionError(f"Search provider '{self.provider}' is unreachable: {exc}") from exc


search_service = SearchService()
