from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class LlmSettingsOut(BaseModel):
    provider: str
    model: str
    base_url: str | None = None
    temperature: float
    max_tokens: int
    key_configured: bool
    providers: list[dict[str, Any]] = Field(default_factory=list)


class LlmSettingsUpdate(BaseModel):
    provider: Literal["nvidia", "ollama", "mock"]
    model: str = Field(min_length=1, max_length=255)
    base_url: str | None = Field(default=None, max_length=500)
    temperature: float = Field(default=0.4, ge=0.0, le=1.5)
    max_tokens: int = Field(default=3072, ge=256, le=8192)


class LlmTestRequest(BaseModel):
    provider: Literal["nvidia", "ollama", "mock"] | None = None
    model: str | None = None
    base_url: str | None = None


class LlmTestResponse(BaseModel):
    ok: bool
    provider: str
    model: str
    latency_ms: int
    sample: str | None = None
    error: str | None = None


class RuntimeInfo(BaseModel):
    app_name: str
    version: str
    environment: str
    search_provider: str
    publishing_mode: str
    checkpointer: str
    github_configured: bool
    nvidia_configured: bool
    mock_external_apis: bool
    approval_ttl_minutes: int
    database_backend: str
    chroma_enabled: bool


class DashboardStats(BaseModel):
    total_workflows: int
    active_workflows: int
    completed_marketing: int
    total_research: int
    pending_approvals: int
    published_posts: int
    total_sources: int
    memory_items: int


class DashboardResponse(BaseModel):
    stats: DashboardStats
    recent_workflows: list[dict[str, Any]]
    pending_approvals: list[dict[str, Any]]
    recent_reports: list[dict[str, Any]]
    recent_activity: list[dict[str, Any]]
    provider: dict[str, Any]


class MemoryItemOut(BaseModel):
    id: str
    namespace: str
    kind: str
    key: str
    content: str
    meta: dict[str, Any] = Field(default_factory=dict)
    created_at: str
    updated_at: str


class HealthResponse(BaseModel):
    status: str
    version: str
    database: str
    llm_provider: str
    llm_configured: bool
    checkpointer: str
    mock_mode: bool
