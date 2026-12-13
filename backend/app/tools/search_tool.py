from __future__ import annotations

import httpx
from pydantic import BaseModel, Field

from app.core.config import settings
from app.core.errors import ToolExecutionError
from app.tools.base import ToolContext, ToolDefinition, ToolRegistry, ToolResult
from app.tools.permissions import ALL_READ_AGENTS
from app.tools.search import search_service


class WebSearchInput(BaseModel):
    query: str = Field(min_length=2, max_length=500)
    max_results: int = Field(default=6, ge=1, le=10)


async def _web_search(args: BaseModel, ctx: ToolContext) -> ToolResult:
    payload = args  # type: WebSearchInput
    results, is_mock = await search_service.search(payload.query, payload.max_results)
    data = {
        "query": payload.query,
        "provider": "mock" if is_mock else settings.search_provider,
        "is_mock": is_mock,
        "results": [result.to_dict() for result in results],
    }
    return ToolResult(
        data=data,
        preview=f"{len(results)} result(s) for '{payload.query}'"
        + (" [MOCK]" if is_mock else ""),
        is_mock=is_mock,
        meta={"provider": data["provider"]},
    )


def register_search_tools(registry: ToolRegistry) -> None:
    registry.register(
        ToolDefinition(
            name="web_search",
            description=(
                "Search the web using the configured adapter (mock, self-hosted SearXNG, or "
                "Tavily). Returns titles, URLs, snippets and whether the data is mock."
            ),
            input_schema=WebSearchInput,
            executor=_web_search,
            permissions=ALL_READ_AGENTS,
            category="web",
            timeout_seconds=settings.search_timeout_seconds + 5,
        )
    )
