from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

from app.database.base import SessionLocal
from app.database.models import AgentOutput
from app.llm.service import LLMService
from app.services.events import event_service
from app.tools.base import ToolContext, ToolRegistry, ToolResult
from app.tools.registry import tool_registry

logger = logging.getLogger(__name__)


@dataclass
class AgentResult:
    summary: str
    content: str = ""
    content_type: str = "markdown"
    data: dict[str, Any] = field(default_factory=dict)
    structured: dict[str, Any] = field(default_factory=dict)
    state_updates: dict[str, Any] = field(default_factory=dict)
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass
class AgentContext:
    workflow_id: str
    user_id: str
    workflow_kind: str
    task: dict[str, Any]
    brief: dict[str, Any]
    query: str
    llm: LLMService
    prior_results: list[dict[str, Any]]
    memory: list[dict[str, Any]]
    extra: dict[str, Any] = field(default_factory=dict)
    tools: ToolRegistry = field(default_factory=lambda: tool_registry)
    agent: str = field(init=False, default="")
    _artifacts: dict[str, AgentOutput | None] = field(default_factory=dict, init=False)

    def __post_init__(self) -> None:
        self.agent = str(self.task.get("agent") or "agent")

    @property
    def platforms(self) -> list[str]:
        return [str(p) for p in (self.brief.get("platforms") or [])]

    async def tool(self, name: str, args: dict[str, Any] | Any) -> ToolResult:
        return await self.tools.execute(
            name,
            args,
            ToolContext(
                workflow_id=self.workflow_id,
                user_id=self.user_id,
                actor=self.agent,
                agent=self.agent,
            ),
        )

    def available_tools(self) -> list[dict[str, Any]]:
        return [
            {"name": desc["name"], "description": desc["description"], "category": desc["category"]}
            for desc in self.tools.descriptors_for_actor(self.agent)
        ]

    async def emit(
        self,
        event_type: str,
        *,
        message: str | None = None,
        data: dict[str, Any] | None = None,
    ) -> None:
        await event_service.emit(
            self.workflow_id,
            event_type,
            agent=self.agent,
            task_key=self.task.get("key"),
            message=message,
            data=data,
        )

    async def save_artifact(
        self,
        content: str,
        *,
        summary: str,
        content_type: str = "markdown",
        meta: dict[str, Any] | None = None,
    ) -> str:
        from app.core.utils import sha256_text

        async with SessionLocal() as session:
            output = AgentOutput(
                workflow_id=self.workflow_id,
                task_id=self.task.get("id"),
                agent=self.agent,
                content=content,
                summary=summary[:4000],
                content_type=content_type,
                content_hash=sha256_text(content),
                meta=meta or {},
            )
            session.add(output)
            await session.commit()
            await session.refresh(output)
            return output.id

    async def load_artifact(self, artifact_id: str | None) -> dict[str, Any] | None:
        if not artifact_id:
            return None
        async with SessionLocal() as session:
            output = await session.get(AgentOutput, artifact_id)
            if output is None:
                return None
            return {
                "id": output.id,
                "agent": output.agent,
                "content": output.content,
                "summary": output.summary,
                "content_type": output.content_type,
                "meta": output.meta or {},
            }

    def prior_artifact_ids(self, agent: str | None = None) -> list[str]:
        ids = []
        for result in self.prior_results:
            if agent and result.get("agent") != agent:
                continue
            if result.get("artifact_id"):
                ids.append(str(result["artifact_id"]))
        return ids

    async def latest_artifact(self, agent: str) -> dict[str, Any] | None:
        ids = self.prior_artifact_ids(agent)
        return await self.load_artifact(ids[-1]) if ids else None

    def memory_brief(self) -> list[dict[str, Any]]:
        return [
            {"kind": item.get("kind"), "key": item.get("key"), "content": item.get("content", "")[:600]}
            for item in self.memory[:6]
        ]
