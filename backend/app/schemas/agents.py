"""Pydantic schemas used as structured-output contracts between agents.

Every agent communicates with the planner via one of these models. The same
models are embedded in prompts for hosted/local LLMs and are validated before
anything is written to the database.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


# --------------------------------------------------------------------------- plans
class PlannedTask(BaseModel):
    key: str = Field(description="Unique short snake_case task key, e.g. competitor_scan")
    title: str
    description: str
    agent: str = Field(description="Agent code that owns the task")
    priority: int = Field(default=5, ge=1, le=10)
    rationale: str = Field(default="", description="Why this task is needed")


class PlanOutput(BaseModel):
    reasoning: str
    tasks: list[PlannedTask] = Field(min_length=1, max_length=8)
    assumptions: list[str] = Field(default_factory=list)


class ResearchPlanOutput(BaseModel):
    reasoning: str
    tasks: list[PlannedTask] = Field(min_length=1, max_length=8)
    coverage_goals: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)


class PlannerReviewOutput(BaseModel):
    decision: Literal["continue", "add_tasks", "ready_for_approval", "revision", "finalize"]
    reasoning: str
    summary: str = ""
    new_tasks: list[PlannedTask] = Field(default_factory=list)
    remove_task_keys: list[str] = Field(default_factory=list)


class ResearchReviewOutput(BaseModel):
    decision: Literal["continue", "add_tasks", "synthesize", "finalize"]
    reasoning: str
    coverage_summary: str = ""
    gaps: list[str] = Field(default_factory=list)
    new_tasks: list[PlannedTask] = Field(default_factory=list)
    source_quality: Literal["low", "medium", "high"] = "medium"


# ----------------------------------------------------------------------- marketing
class Persona(BaseModel):
    name: str
    description: str
    pain_points: list[str] = Field(default_factory=list)
    motivations: list[str] = Field(default_factory=list)


class PlatformRecommendation(BaseModel):
    platform: str
    rationale: str
    cadence: str


class CalendarItem(BaseModel):
    day: int = Field(ge=1, le=90)
    date_label: str = ""
    platform: str
    topic: str
    format: str = "post"
    hook: str = ""
    cta: str = ""


class MetricTarget(BaseModel):
    metric: str
    target: str
    rationale: str = ""


class StrategyOutput(BaseModel):
    positioning: str
    value_proposition: str
    key_messages: list[str] = Field(default_factory=list)
    personas: list[Persona] = Field(default_factory=list)
    recommended_platforms: list[PlatformRecommendation] = Field(default_factory=list)
    content_pillars: list[str] = Field(default_factory=list)
    calendar: list[CalendarItem] = Field(default_factory=list)
    success_metrics: list[MetricTarget] = Field(default_factory=list)
    competitor_angles: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)


class SourceRef(BaseModel):
    url: str
    title: str = ""
    source_type: str = "web"
    is_mock: bool = False
    published_at: str | None = None


class CompetitorProfile(BaseModel):
    name: str
    positioning: str
    strengths: list[str] = Field(default_factory=list)
    weaknesses: list[str] = Field(default_factory=list)
    recent_moves: list[str] = Field(default_factory=list)
    source_urls: list[str] = Field(default_factory=list)


class TrendFinding(BaseModel):
    title: str
    insight: str
    confidence: Literal["verified", "inferred"] = "inferred"
    source_urls: list[str] = Field(default_factory=list)


class CompetitorResearchOutput(BaseModel):
    summary: str
    competitors: list[CompetitorProfile] = Field(default_factory=list)
    trends: list[TrendFinding] = Field(default_factory=list)
    opportunities: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    sources: list[SourceRef] = Field(default_factory=list)
    research_gaps: list[str] = Field(default_factory=list)


class CopyDraft(BaseModel):
    platform: str
    title: str = ""
    body: str
    hashtags: list[str] = Field(default_factory=list)
    cta: str = ""
    image_prompt: str = ""
    best_posting_time: str = ""


class CopyOutput(BaseModel):
    drafts: list[CopyDraft] = Field(min_length=1)
    revision_notes: str = ""


class AnalyticsPlatformMetric(BaseModel):
    platform: str
    impressions: int = 0
    engagements: int = 0
    clicks: int = 0
    conversions: int = 0
    engagement_rate: float = 0.0


class AnalyticsOutput(BaseModel):
    summary: str
    platform_metrics: list[AnalyticsPlatformMetric] = Field(default_factory=list)
    insights: list[str] = Field(default_factory=list)
    next_actions: list[str] = Field(default_factory=list)
    confidence: Literal["mock", "observed", "estimated"] = "mock"


# ------------------------------------------------------------------------ research
class Finding(BaseModel):
    claim: str
    detail: str
    source_urls: list[str] = Field(default_factory=list)
    confidence: Literal["verified", "inferred"] = "inferred"
    category: str = "general"


class ResearchFindingsOutput(BaseModel):
    summary: str
    key_findings: list[Finding] = Field(default_factory=list)
    new_research_questions: list[str] = Field(default_factory=list)
    sources: list[SourceRef] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class VerifiedFact(BaseModel):
    statement: str
    source_urls: list[str] = Field(default_factory=list)


class AnalysisSection(BaseModel):
    heading: str
    body: str
    confidence: Literal["verified", "inferred", "mixed"] = "inferred"


class ReportOutput(BaseModel):
    title: str
    executive_summary: str
    verified_facts: list[VerifiedFact] = Field(default_factory=list)
    analysis: list[AnalysisSection] = Field(default_factory=list)
    key_findings: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    sources: list[SourceRef] = Field(default_factory=list)
    report_markdown: str


# -------------------------------------------------------------------------- tools
class ToolSelectionOutput(BaseModel):
    tools: list[str] = Field(default_factory=list)
    reasoning: str = ""


class LlmProbeOutput(BaseModel):
    status: Literal["ok"]
    reply: str
