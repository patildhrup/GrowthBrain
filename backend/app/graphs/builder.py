from __future__ import annotations

from typing import Any

from langgraph.graph import END, START, StateGraph

from app.graphs.common import (
    approval_gate_node,
    execute_node,
    finalize_node,
    planner_node,
    prepare_approval_node,
    review_node,
)
from app.graphs.state import WorkflowState


def _after_planner(state: WorkflowState) -> str:
    action = state.get("next_action") or "review"
    return action if action in ("execute", "review") else "review"


def _after_review(state: WorkflowState) -> str:
    action = state.get("next_action") or "finalize"
    if action in ("execute", "prepare_approval", "finalize"):
        return action
    return "finalize"


def _after_gate(state: WorkflowState) -> str:
    action = state.get("next_action") or "finalize"
    if action in ("execute", "review", "finalize"):
        return action
    return "finalize"


def build_marketing_graph(checkpointer: Any = None):
    graph = StateGraph(WorkflowState)
    graph.add_node("planner", planner_node)
    graph.add_node("execute", execute_node)
    graph.add_node("review", review_node)
    graph.add_node("prepare_approval", prepare_approval_node)
    graph.add_node("approval_gate", approval_gate_node)
    graph.add_node("finalize", finalize_node)

    graph.add_edge(START, "planner")
    graph.add_conditional_edges(
        "planner",
        _after_planner,
        {"execute": "execute", "review": "review"},
    )
    graph.add_edge("execute", "review")
    graph.add_conditional_edges(
        "review",
        _after_review,
        {
            "execute": "execute",
            "prepare_approval": "prepare_approval",
            "finalize": "finalize",
        },
    )
    graph.add_edge("prepare_approval", "approval_gate")
    graph.add_conditional_edges(
        "approval_gate",
        _after_gate,
        {"execute": "execute", "review": "review", "finalize": "finalize"},
    )
    graph.add_edge("finalize", END)
    return graph.compile(checkpointer=checkpointer)


def build_research_graph(checkpointer: Any = None):
    graph = StateGraph(WorkflowState)
    graph.add_node("planner", planner_node)
    graph.add_node("execute", execute_node)
    graph.add_node("review", review_node)
    graph.add_node("finalize", finalize_node)

    graph.add_edge(START, "planner")
    graph.add_conditional_edges(
        "planner",
        _after_planner,
        {"execute": "execute", "review": "review"},
    )
    graph.add_edge("execute", "review")
    graph.add_conditional_edges(
        "review",
        _after_review,
        {"execute": "execute", "finalize": "finalize"},
    )
    graph.add_edge("finalize", END)
    return graph.compile(checkpointer=checkpointer)
