from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ------------------------------------------------------------------ requests
class MarketingStartRequest(BaseModel):
    product_name: str = Field(min_length=2, max_length=120)
    product_description: str = Field(min_length=20, max_length=8000)
    objective: str = Field(min_length=5, max_length=1000)
    target_audience: str = Field(min_length=5, max_length=2000)
    brand_voice: str = Field(min_length=3, max_length=1000)
    platforms: list[str] = Field(min_length=1, max_length=6)
    website: str | None = Field(default=None, max_length=500)
    campaign_name: str | None = Field(default=None, max_length=200)
    duration_days: int = Field(default=30, ge=7, le=90)
    max_iterations: int | None = Field(default=None, ge=1, le=8)
    posting_timezone: str = Field(default="UTC", max_length=80)
    brand_profile_id: str | None = Field(default=None, max_length=32)
    schedule_posts: bool = Field(
        default=False,
        description="Schedule approved drafts one day apart instead of publishing immediately.",
    )

    @field_validator("platforms")
    @classmethod
    def _validate_platforms(cls, value: list[str]) -> list[str]:
        allowed = {"linkedin", "instagram", "x", "facebook", "tiktok", "youtube", "blog"}
        cleaned = [p.strip().lower() for p in value if p.strip()]
        invalid = [p for p in cleaned if p not in allowed]
        if invalid:
            raise ValueError(f"Unsupported platforms: {', '.join(invalid)}")
        if not cleaned:
            raise ValueError("At least one platform is required")
        return list(dict.fromkeys(cleaned))


class ResearchStartRequest(BaseModel):
    query: str = Field(min_length=8, max_length=4000)
    depth: int = Field(default=2, ge=1, le=5)
    focus_areas: list[str] = Field(default_factory=list, max_length=8)
    max_iterations: int | None = Field(default=None, ge=1, le=8)


class ApprovalDecisionRequest(BaseModel):
    decision: Literal["approve", "reject"]
    reason: str | None = Field(default=None, max_length=2000)
    decided_by: str = Field(default="demo-user", max_length=120)


# ---------------------------------------------------------------- workflow data
class TaskOut(ORMModel):
    id: str
    key: str
    title: str
    description: str | None = None
    agent: str
    status: str
    priority: int
    iteration: int
    result_ref: str | None = None
    summary: str | None = None
    error: str | None = None
    created_at: datetime
    completed_at: datetime | None = None


class WorkflowSummary(ORMModel):
    id: str
    kind: str
    title: str
    status: str
    goal: str
    current_agent: str | None = None
    current_task: str | None = None
    iteration: int
    max_iterations: int
    approval_status: str | None = None
    result_summary: str | None = None
    error: str | None = None
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None = None


class WorkflowDetail(WorkflowSummary):
    input_payload: dict[str, Any] = Field(default_factory=dict)
    tasks: list[TaskOut] = Field(default_factory=list)
    meta: dict[str, Any] = Field(default_factory=dict)


class DraftOut(ORMModel):
    id: str
    workflow_id: str
    platform: str
    title: str | None = None
    body: str
    hashtags: list[str] = Field(default_factory=list)
    cta: str | None = None
    status: str
    revision: int
    content_hash: str
    scheduled_for: datetime | None = None
    published_at: datetime | None = None
    created_at: datetime


class ApprovalOut(ORMModel):
    id: str
    workflow_id: str
    draft_ids: list[str] = Field(default_factory=list)
    content_hash: str
    status: str
    requested_at: datetime
    expires_at: datetime
    decided_at: datetime | None = None
    decided_by: str | None = None
    decision_reason: str | None = None
    meta: dict[str, Any] = Field(default_factory=dict)


class ApprovalDetail(ApprovalOut):
    drafts: list[DraftOut] = Field(default_factory=list)
    workflow_title: str | None = None
    workflow_status: str | None = None


class CampaignOut(ORMModel):
    id: str
    workflow_id: str
    name: str
    objective: str | None = None
    strategy: dict[str, Any] = Field(default_factory=dict)
    platforms: list[str] = Field(default_factory=list)
    status: str
    created_at: datetime
    updated_at: datetime


class PublicationOut(ORMModel):
    id: str
    workflow_id: str
    draft_id: str
    platform: str
    adapter: str
    mode: str
    external_id: str | None = None
    status: str
    published_at: datetime


class WorkflowEventOut(ORMModel):
    id: int
    workflow_id: str
    type: str
    agent: str | None = None
    task_key: str | None = None
    message: str | None = None
    data: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class AgentOutputOut(ORMModel):
    id: str
    workflow_id: str
    task_id: str | None = None
    agent: str
    summary: str | None = None
    content_type: str
    content: str
    meta: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class ResearchSourceOut(ORMModel):
    id: str
    url: str
    canonical_url: str
    title: str | None = None
    snippet: str | None = None
    content_hash: str | None = None
    source_type: str
    is_verified: bool
    is_mock: bool = False
    fetched_at: datetime


class ResearchReportOut(ORMModel):
    id: str
    workflow_id: str
    query: str
    title: str
    executive_summary: str
    report_markdown: str
    verified_facts: list[dict[str, Any]] = Field(default_factory=list)
    analysis: list[dict[str, Any]] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    sources: list[dict[str, Any]] = Field(default_factory=list)
    source_count: int
    created_at: datetime


class ResearchHistoryOut(ORMModel):
    id: str
    workflow_id: str
    query: str
    depth: int
    status: str
    summary: str | None = None
    source_count: int
    created_at: datetime
    completed_at: datetime | None = None


class AnalyticsOut(ORMModel):
    id: str
    workflow_id: str
    platform: str | None = None
    metrics: dict[str, Any] = Field(default_factory=dict)
    insights: list[str] = Field(default_factory=list)
    is_mock: bool
    collected_at: datetime


class StartWorkflowResponse(BaseModel):
    workflow_id: str
    status: str
    kind: str
    stream_url: str


class PaginatedWorkflows(BaseModel):
    items: list[WorkflowSummary]
    total: int


class WorkflowBundle(BaseModel):
    workflow: WorkflowDetail
    events: list[WorkflowEventOut] = Field(default_factory=list)
    drafts: list[DraftOut] = Field(default_factory=list)
    approval: ApprovalOut | None = None
    report: ResearchReportOut | None = None
    analytics: list[AnalyticsOut] = Field(default_factory=list)
    publications: list[PublicationOut] = Field(default_factory=list)
    outputs: list[AgentOutputOut] = Field(default_factory=list)
    campaign: CampaignOut | None = None


class ApprovalResolvedResponse(BaseModel):
    approval_id: str
    status: str
    workflow_id: str
    published: bool = False
