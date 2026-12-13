from __future__ import annotations

from app.tools.base import ToolRegistry
from app.tools.github import register_github_tools
from app.tools.research import register_research_tools
from app.tools.rss import register_rss_tools
from app.tools.search_tool import register_search_tools
from app.tools.social import register_publishing_tools
from app.tools.web import register_web_tools


def build_default_registry() -> ToolRegistry:
    registry = ToolRegistry()
    register_search_tools(registry)
    register_web_tools(registry)
    register_github_tools(registry)
    register_rss_tools(registry)
    register_research_tools(registry)
    register_publishing_tools(registry)
    return registry


tool_registry = build_default_registry()
