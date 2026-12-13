from __future__ import annotations

from app.agents.base import AgentContext, AgentResult
from app.agents.research.common import run_research_agent


async def run_framework_research(ctx: AgentContext) -> AgentResult:
    query = ctx.query or str(ctx.brief.get("query") or "")
    return await run_research_agent(
        ctx,
        heading="Framework and technology comparison",
        tool_calls=[
            ("web_search", {"query": f"{query} framework comparison architecture trade-offs", "max_results": 7}),
            ("web_search", {"query": f"{query} limitations security maturity production", "max_results": 6}),
            (
                "github_search_repos",
                {"query": f"{query} framework", "sort": "stars", "max_results": 5},
            ),
        ],
    )
