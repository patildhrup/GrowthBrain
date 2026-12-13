from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel, ValidationError

from app.core.errors import NotFoundError, PermissionDeniedError, ToolExecutionError
from app.core.utils import truncate
from app.database.base import SessionLocal
from app.database.models import ToolExecution

logger = logging.getLogger(__name__)


@dataclass
class ToolContext:
    workflow_id: str | None
    user_id: str | None
    actor: str
    agent: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class ToolResult:
    data: Any
    preview: str
    is_mock: bool = False
    meta: dict[str, Any] = field(default_factory=dict)


Executor = Callable[[BaseModel, ToolContext], Awaitable[ToolResult]]


@dataclass
class ToolDefinition:
    name: str
    description: str
    input_schema: type[BaseModel]
    executor: Executor
    permissions: frozenset[str]
    category: str = "general"
    sensitive: bool = False
    timeout_seconds: float = 30.0
    max_retries: int = 0

    def descriptor(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "category": self.category,
            "sensitive": self.sensitive,
            "input_schema": self.input_schema.model_json_schema(),
            "permitted_actors": sorted(self.permissions),
        }


class ToolRegistry:
    """Central registry of capability-scoped tools.

    Agents never import provider SDKs directly. They resolve tools by name,
    and the registry enforces:
      * input validation (Pydantic),
      * actor permissions (e.g. only the publisher may publish),
      * timeouts and bounded retries,
      * audit logging of every execution + an SSE event.
    """

    def __init__(self) -> None:
        self._tools: dict[str, ToolDefinition] = {}

    def register(self, tool: ToolDefinition) -> None:
        if tool.name in self._tools:
            raise ValueError(f"Duplicate tool name: {tool.name}")
        self._tools[tool.name] = tool

    def get(self, name: str) -> ToolDefinition:
        tool = self._tools.get(name)
        if tool is None:
            raise NotFoundError(f"Unknown tool '{name}'")
        return tool

    def all_tools(self) -> list[ToolDefinition]:
        return sorted(self._tools.values(), key=lambda tool: tool.name)

    def list_for_actor(self, actor: str) -> list[ToolDefinition]:
        return [tool for tool in self.all_tools() if actor in tool.permissions]

    def descriptors_for_actor(self, actor: str) -> list[dict[str, Any]]:
        return [tool.descriptor() for tool in self.list_for_actor(actor)]

    def describe(self) -> list[dict[str, Any]]:
        return [tool.descriptor() for tool in self.all_tools()]

    async def execute(
        self,
        name: str,
        args: dict[str, Any] | BaseModel,
        ctx: ToolContext,
    ) -> ToolResult:
        tool = self.get(name)
        if ctx.actor not in tool.permissions:
            await self._audit(
                tool_name=name,
                ctx=ctx,
                status="denied",
                args=args,
                error=f"actor '{ctx.actor}' is not permitted to use this tool",
            )
            raise PermissionDeniedError(
                f"Agent '{ctx.actor}' cannot use tool '{name}'. "
                f"Permitted actors: {', '.join(sorted(tool.permissions))}."
            )
        try:
            payload = args if isinstance(args, BaseModel) else tool.input_schema.model_validate(args)
        except ValidationError as exc:
            await self._audit(tool_name=name, ctx=ctx, status="validation_error", args=args, error=str(exc))
            raise ToolExecutionError(f"Invalid arguments for tool '{name}': {exc}") from exc

        started = time.perf_counter()
        last_error: Exception | None = None
        for attempt in range(tool.max_retries + 1):
            try:
                result = await asyncio.wait_for(
                    tool.executor(payload, ctx), timeout=tool.timeout_seconds
                )
                latency = (time.perf_counter() - started) * 1000
                await self._audit(
                    tool_name=name,
                    ctx=ctx,
                    status="success",
                    args=payload,
                    result=result,
                    latency_ms=latency,
                )
                logger.info(
                    "tool=%s actor=%s workflow=%s mock=%s %.0fms",
                    name,
                    ctx.actor,
                    ctx.workflow_id,
                    result.is_mock,
                    latency,
                )
                return result
            except (PermissionDeniedError, ToolExecutionError) as exc:
                last_error = exc
                if attempt >= tool.max_retries:
                    break
            except asyncio.TimeoutError as exc:
                last_error = ToolExecutionError(
                    f"Tool '{name}' timed out after {tool.timeout_seconds:.0f}s"
                )
                if attempt >= tool.max_retries:
                    break
            except Exception as exc:  # noqa: BLE001 - transformed into a typed tool error
                last_error = ToolExecutionError(f"Tool '{name}' failed: {exc}")
                if attempt >= tool.max_retries:
                    break
        latency = (time.perf_counter() - started) * 1000
        await self._audit(
            tool_name=name,
            ctx=ctx,
            status="failed",
            args=payload,
            error=str(last_error),
            latency_ms=latency,
        )
        raise last_error or ToolExecutionError(f"Tool '{name}' failed")

    async def _audit(
        self,
        *,
        tool_name: str,
        ctx: ToolContext,
        status: str,
        args: dict[str, Any] | BaseModel,
        result: ToolResult | None = None,
        error: str | None = None,
        latency_ms: float | None = None,
    ) -> None:
        if isinstance(args, BaseModel):
            args_payload = args.model_dump(mode="json")
        else:
            args_payload = {key: value for key, value in dict(args).items() if key != "api_key"}
        try:
            async with SessionLocal() as session:
                session.add(
                    ToolExecution(
                        workflow_id=ctx.workflow_id,
                        agent=ctx.agent,
                        actor=ctx.actor,
                        tool_name=tool_name,
                        status=status,
                        args=args_payload,
                        result_preview=truncate(result.preview if result else None, 1500),
                        error=truncate(error, 2000),
                        latency_ms=round(latency_ms, 2) if latency_ms is not None else None,
                        is_mock=bool(result.is_mock) if result else False,
                    )
                )
                await session.commit()
        except Exception:  # pragma: no cover - audit must never break execution
            logger.exception("Failed to persist tool audit entry for %s", tool_name)

        if ctx.workflow_id:
            try:
                from app.services.events import event_service

                await event_service.emit(
                    ctx.workflow_id,
                    "tool.executed",
                    agent=ctx.agent,
                    message=f"{tool_name} → {status}",
                    data={
                        "tool": tool_name,
                        "status": status,
                        "is_mock": bool(result.is_mock) if result else False,
                        "latency_ms": round(latency_ms, 1) if latency_ms else None,
                        "preview": truncate(result.preview if result else error, 280),
                    },
                )
            except Exception:  # pragma: no cover
                logger.debug("event emit failed for tool audit", exc_info=True)
