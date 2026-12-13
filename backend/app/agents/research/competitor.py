from __future__ import annotations

from app.agents.base import AgentContext, AgentResult
from app.agents.research.common import run_research_agent


async def run_competitor_research(ctx: AgentContext) -> AgentResult:
    query = ctx.query or str(ctx.brief.get("query") or "")
    return await run_research_agent(
        ctx,
        heading="Competitor and market landscape",
        tool_calls=[
            (
                "competitor_research",
                {
                    "query": query,
                    "competitor_names": list(ctx.brief.get("competitor_names") or [])[:4],
                    "max_results_per_query": 5,
                },
            ),
            ("web_search", {"query": f"{query} recent announcements funding 2026", "max_results": 6}),
            ("rss_read", {"max_items": 10, "keywords": ["launch", "funding", "acquisition", "AI", "platform"]}),
        ],
    )
