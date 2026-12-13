from __future__ import annotations

import logging
from typing import Any

from app.agents.base import AgentContext, AgentResult
from app.agents.research.common import run_research_agent

logger = logging.getLogger(__name__)


async def run_ecosystem_research(ctx: AgentContext) -> AgentResult:
    query = ctx.query or str(ctx.brief.get("query") or "")
    focus = " ".join(list(ctx.brief.get("focus_areas") or [])[:3])
    search_query = f"{query} {focus}".strip()
    details: list[dict[str, Any]] = []
    payloads: dict[str, Any] = {}
    try:
        result = await ctx.tool(
            "github_search_repos",
            {"query": search_query, "sort": "stars", "max_results": 6},
        )
        payloads["github_search_repos"] = result.data
        repos = (result.data or {}).get("repositories") or []
        for repo in repos[:3]:
            name = repo.get("full_name")
            if not name:
                continue
            try:
                detail = await ctx.tool("github_repo_details", {"repo": name})
                details.append(detail.data)
            except Exception as exc:
                logger.info("repo detail failed for %s: %s", name, exc)
    except Exception as exc:
        logger.info("github search failed in ecosystem agent: %s", exc)

    return await run_research_agent(
        ctx,
        heading="Open-source ecosystem and adoption signals",
        tool_calls=[
            ("web_search", {"query": f"{query} open source ecosystem integration SDK", "max_results": 6}),
            ("web_search", {"query": f"{query} github repository license maintainers", "max_results": 5}),
        ],
        extra_context={"repository_details": details},
        extra_payloads=payloads,
    )
