from __future__ import annotations

from app.agents.base import AgentContext, AgentResult
from app.agents.research.common import run_research_agent


async def run_partner_research(ctx: AgentContext) -> AgentResult:
    query = ctx.query or str(ctx.brief.get("query") or "")
    return await run_research_agent(
        ctx,
        heading="Partnership and go-to-market landscape",
        tool_calls=[
            (
                "competitor_research",
                {
                    "query": f"{query} partnerships integrations channel ecosystem",
                    "max_results_per_query": 5,
                },
            ),
            ("web_search", {"query": f"{query} integration announcement partner program", "max_results": 6}),
        ],
    )
