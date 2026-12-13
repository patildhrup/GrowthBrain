from __future__ import annotations

from pydantic import BaseModel, Field

from app.tools.base import ToolContext, ToolDefinition, ToolRegistry, ToolResult
from app.tools.permissions import PLANNER_ONLY, RESEARCH_AGENTS
from app.tools.search import search_service


class CompetitorResearchInput(BaseModel):
    query: str = Field(min_length=2, max_length=300)
    competitor_names: list[str] = Field(default_factory=list, max_length=5)
    max_results_per_query: int = Field(default=4, ge=1, le=8)


async def _competitor_research(args: BaseModel, ctx: ToolContext) -> ToolResult:
    payload = args  # type: CompetitorResearchInput
    queries = [payload.query]
    for name in payload.competitor_names[:4]:
        queries.append(f"{name} product positioning strengths weaknesses recent news")
    queries.append(f"{payload.query} market trends 2026")
    collected = []
    mock_flags = []
    for query in queries[:6]:
        results, is_mock = await search_service.search(query, payload.max_results_per_query)
        mock_flags.append(is_mock)
        collected.append(
            {
                "query": query,
                "is_mock": is_mock,
                "results": [result.to_dict() for result in results],
            }
        )
    total = sum(len(item["results"]) for item in collected)
    is_mock = all(mock_flags) if mock_flags else True
    return ToolResult(
        data={"is_mock": is_mock, "queries": collected},
        preview=f"{total} competitor/trend result(s)" + (" [MOCK]" if is_mock else ""),
        is_mock=is_mock,
    )


class MemorySearchInput(BaseModel):
    query: str = Field(min_length=2, max_length=500)
    kinds: list[str] = Field(default_factory=list, max_length=8)
    top_k: int = Field(default=5, ge=1, le=10)


async def _memory_search(args: BaseModel, ctx: ToolContext) -> ToolResult:
    from app.memory.long_term import long_term_memory

    payload = args  # type: MemorySearchInput
    if not ctx.user_id:
        return ToolResult(data={"items": []}, preview="No user context")
    items = await long_term_memory.retrieve(
        user_id=ctx.user_id,
        query=payload.query,
        kinds=payload.kinds or None,
        top_k=payload.top_k,
    )
    return ToolResult(
        data={"items": items},
        preview=f"{len(items)} memory item(s) retrieved",
    )


def register_research_tools(registry: ToolRegistry) -> None:
    registry.register(
        ToolDefinition(
            name="competitor_research",
            description=(
                "Run a multi-query competitor and trend scan via the configured search adapter. "
                "Returns grouped results with source URLs and a mock flag."
            ),
            input_schema=CompetitorResearchInput,
            executor=_competitor_research,
            permissions=RESEARCH_AGENTS | {"research.competitor"},
            category="research",
            timeout_seconds=60,
        )
    )
    registry.register(
        ToolDefinition(
            name="memory_search",
            description=(
                "Retrieve relevant long-term memory (brand voice, past campaign insights, "
                "prior research) before planning. Recency and lexical relevance ranked."
            ),
            input_schema=MemorySearchInput,
            executor=_memory_search,
            permissions=PLANNER_ONLY | RESEARCH_AGENTS,
            category="memory",
            timeout_seconds=20,
        )
    )
