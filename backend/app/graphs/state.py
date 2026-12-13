from __future__ import annotations

from typing import Any, TypedDict


class WorkflowState(TypedDict, total=False):
    """Compact graph state.

    Full agent artifacts live in ``agent_outputs``; the graph only carries IDs,
    summaries and routing metadata so checkpoints stay small and replayable.
    """

    workflow_id: str
    user_id: str
    kind: str
    title: str
    goal: str
    brief: dict[str, Any]
    query: str
    depth: int
    focus_areas: list[str]

    tasks: list[dict[str, Any]]
    results: list[dict[str, Any]]
    iteration: int
    max_iterations: int
    max_tasks: int

    current_task_key: str | None
    current_agent: str | None
    next_action: str
    status: str
    error: str | None

    feedback: str | None
    revisions: int
    approval_id: str | None
    approval_status: str | None
    draft_ids: list[str]
    campaign_id: str | None
    report_id: str | None
    report_exists: bool
    publications: list[dict[str, Any]]
    publication_failures: list[dict[str, Any]]
    analytics_done: bool

    memory: list[dict[str, Any]]
    planner_notes: str
    coverage_goals: list[str]
    research_findings: bool
    research_source_count: int
    final_summary: str
