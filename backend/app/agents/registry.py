from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Awaitable, Callable

from app.agents.base import AgentContext, AgentResult
from app.agents.marketing.analyst import run_analyst
from app.agents.marketing.copywriter import run_copywriter
from app.agents.marketing.publisher import run_publisher
from app.agents.marketing.strategist import run_strategist
from app.agents.marketing.trend_watcher import run_trend_watcher
from app.agents.research.competitor import run_competitor_research
from app.agents.research.ecosystem import run_ecosystem_research
from app.agents.research.framework import run_framework_research
from app.agents.research.partner import run_partner_research
from app.agents.research.synthesizer import run_synthesizer

AgentRunner = Callable[[AgentContext], Awaitable[AgentResult]]


@dataclass(frozen=True)
class AgentSpec:
    code: str
    label: str
    description: str
    kind: str
    runner: AgentRunner
    dangerous: bool = False


AGENTS: dict[str, AgentSpec] = {
    # ------------------------------------------------------------- marketing
    "trend_watcher": AgentSpec(
        code="trend_watcher",
        label="Competitor & Trend Watcher",
        description="Scans competitor moves, category trends and recent signals with cited sources.",
        kind="marketing",
        runner=run_trend_watcher,
    ),
    "strategist": AgentSpec(
        code="strategist",
        label="Strategist",
        description="Turns the brief and market evidence into positioning, pillars, personas and a calendar.",
        kind="marketing",
        runner=run_strategist,
    ),
    "copywriter": AgentSpec(
        code="copywriter",
        label="Copywriter",
        description="Writes platform-native drafts. Has no publishing permission.",
        kind="marketing",
        runner=run_copywriter,
    ),
    "publisher": AgentSpec(
        code="publisher",
        label="Publisher",
        description="Publishes only after independently verifying a human approval and content hash.",
        kind="marketing",
        runner=run_publisher,
        dangerous=True,
    ),
    "analyst": AgentSpec(
        code="analyst",
        label="Analytics & Feedback",
        description="Interprets performance (labelled when synthetic) and stores durable learnings.",
        kind="marketing",
        runner=run_analyst,
    ),
    # -------------------------------------------------------------- research
    "research.competitor": AgentSpec(
        code="research.competitor",
        label="Competitor Researcher",
        description="Maps direct/adjacent competitors, positioning and recent market signals.",
        kind="research",
        runner=run_competitor_research,
    ),
    "research.ecosystem": AgentSpec(
        code="research.ecosystem",
        label="Ecosystem & OSS Researcher",
        description="Scans GitHub repositories, licences, maintainer momentum and integration signals.",
        kind="research",
        runner=run_ecosystem_research,
    ),
    "research.framework": AgentSpec(
        code="research.framework",
        label="Framework Researcher",
        description="Compares frameworks/technologies on maturity, trade-offs and fit.",
        kind="research",
        runner=run_framework_research,
    ),
    "research.partner": AgentSpec(
        code="research.partner",
        label="Partner Researcher",
        description="Finds integration, channel and co-marketing partners with evidence.",
        kind="research",
        runner=run_partner_research,
    ),
    "research.synthesizer": AgentSpec(
        code="research.synthesizer",
        label="Synthesis & Report Writer",
        description="Writes the source-grounded executive report and separates fact from inference.",
        kind="research",
        runner=run_synthesizer,
    ),
}


def agent_spec(code: str) -> AgentSpec:
    try:
        return AGENTS[code]
    except KeyError as exc:
        raise KeyError(f"Unknown agent '{code}'") from exc


def agents_for_kind(kind: str) -> list[AgentSpec]:
    return [spec for spec in AGENTS.values() if spec.kind == kind]


def is_known_agent(kind: str, code: str) -> bool:
    spec = AGENTS.get(code)
    return bool(spec and spec.kind == kind)


def agent_label(code: str | None) -> str:
    if not code:
        return "Workflow"
    spec = AGENTS.get(code)
    if spec:
        return spec.label
    if code == "planner":
        return "Planner / Orchestrator"
    if code == "approval_gate":
        return "Human Approval Gate"
    if code == "research.planner":
        return "Research Planner"
    return code.replace("_", " ").replace(".", " / ").title()


def agent_catalog() -> list[dict[str, Any]]:
    return [
        {
            "code": spec.code,
            "label": spec.label,
            "description": spec.description,
            "kind": spec.kind,
            "dangerous": spec.dangerous,
        }
        for spec in AGENTS.values()
    ]
