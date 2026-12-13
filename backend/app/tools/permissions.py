from __future__ import annotations

"""Shared permission sets for the dynamic tool registry."""

RESEARCH_AGENTS = frozenset(
    {
        "trend_watcher",
        "strategist",
        "research.competitor",
        "research.ecosystem",
        "research.framework",
        "research.partner",
        "research.synthesizer",
        "planner",
        "system",
    }
)

ALL_READ_AGENTS = frozenset(
    {
        "trend_watcher",
        "strategist",
        "copywriter",
        "research.competitor",
        "research.ecosystem",
        "research.framework",
        "research.partner",
        "research.synthesizer",
        "planner",
        "system",
    }
)

PUBLISHER_ONLY = frozenset({"publisher", "system"})
ANALYST_ONLY = frozenset({"analyst", "system"})
PLANNER_ONLY = frozenset({"planner", "strategist", "research.synthesizer", "system"})
