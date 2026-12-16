from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any, TypeVar

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, ValidationError

from app.core.config import settings
from app.core.errors import LLMError, LLMNotConfiguredError
from app.core.utils import extract_json_candidates, truncate
from app.llm.mock import MockLLM

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)


@dataclass
class LLMConfig:
    provider: str
    model: str
    base_url: str | None
    temperature: float = 0.4
    max_tokens: int = 3072
    api_key: str | None = None
    timeout: int = 120
    is_mock: bool = False

    @property
    def display_name(self) -> str:
        return f"{self.provider}:{self.model}"


@dataclass
class StructuredResult:
    data: BaseModel
    provider: str
    model: str
    latency_ms: int
    is_mock: bool
    attempts: int = 1
    meta: dict[str, Any] = field(default_factory=dict)


def resolve_env_config(
    provider: str | None = None,
    model: str | None = None,
    base_url: str | None = None,
    temperature: float | None = None,
    max_tokens: int | None = None,
) -> LLMConfig:
    provider = (provider or settings.llm_provider).lower()
    if provider == "nvidia":
        resolved_base = (base_url or settings.nvidia_base_url).rstrip("/")
        resolved_model = model or settings.nvidia_model
        api_key = settings.nvidia_api_key
    elif provider == "ollama":
        resolved_base = (base_url or settings.ollama_base_url).rstrip("/")
        resolved_model = model or settings.ollama_model
        api_key = "ollama"
    elif provider == "mock":
        return LLMConfig(
            provider="mock",
            model=model or "growthbrain-deterministic-v1",
            base_url=None,
            is_mock=True,
            temperature=0.0,
            max_tokens=max_tokens or settings.llm_max_tokens,
        )
    else:
        raise LLMNotConfiguredError(f"Unsupported LLM provider '{provider}'")

    if provider == "nvidia" and not api_key:
        raise LLMNotConfiguredError(
            "NVIDIA_API_KEY is not set. Add it to backend/.env, choose a local Ollama "
            "provider in Settings, or explicitly switch to the labelled mock provider."
        )
    return LLMConfig(
        provider=provider,
        model=resolved_model,
        base_url=resolved_base,
        api_key=api_key,
        temperature=settings.llm_temperature if temperature is None else temperature,
        max_tokens=max_tokens or settings.llm_max_tokens,
        timeout=settings.llm_timeout_seconds,
    )


class LLMService:
    """Provider-agnostic structured-output client.

    The concrete transport is LangChain's OpenAI-compatible client, which works
    with NVIDIA NIM, Ollama and any other OpenAI-compatible gateway. The mock
    provider bypasses the network and is always surfaced as ``is_mock``.
    """

    def __init__(self, config: LLMConfig) -> None:
        self.config = config

    async def _complete(self, system: str, user: str) -> str:
        if self.config.is_mock:
            # Mock generation happens at schema level in ``structured``.
            raise RuntimeError("mock provider does not use raw completions")
        client = ChatOpenAI(
            model=self.config.model,
            api_key=self.config.api_key or "not-needed",
            base_url=self.config.base_url or None,
            temperature=self.config.temperature,
            max_tokens=self.config.max_tokens,
            timeout=self.config.timeout,
            max_retries=0,
        )
        response = await client.ainvoke(
            [SystemMessage(content=system), HumanMessage(content=user)]
        )
        content = response.content
        if isinstance(content, list):
            content = "\n".join(str(part) for part in content)
        return str(content or "")

    async def structured(
        self,
        schema: type[T],
        *,
        system: str,
        user: str,
        context: dict[str, Any] | None = None,
        agent: str = "agent",
        max_attempts: int | None = None,
    ) -> StructuredResult:
        context = context or {}
        started = time.perf_counter()
        if self.config.is_mock:
            mock = MockLLM()
            data = mock.generate(schema.__name__, context=context, system=system, user=user)
            latency = int((time.perf_counter() - started) * 1000)
            logger.info("LLM[mock] %s -> %s (%dms)", agent, schema.__name__, latency)
            return StructuredResult(
                data=data,
                provider="mock",
                model=self.config.model,
                latency_ms=latency,
                is_mock=True,
            )

        schema_json = schema.model_json_schema()
        base_prompt = (
            f"{user}\n\n"
            "### Response contract\n"
            f"Return exactly one complete JSON object that validates against this JSON Schema "
            f"({schema.__name__}). Output raw JSON only: no markdown fences, no commentary, "
            "no trailing commas, and no text after the closing brace. Escape newlines inside "
            "string values as \\n. Finish the whole object before you stop generating.\n"
            f"{schema_json}\n"
        )
        attempts = max(1, max_attempts or (settings.llm_max_retries + 1))
        last_error: Exception | None = None
        last_raw = ""
        for attempt in range(1, attempts + 1):
            repair = ""
            if last_error is not None:
                repair = (
                    "\nYour previous response was rejected. Error: "
                    f"{truncate(str(last_error), 500)}.\n"
                    "Try again. Return ONLY one complete, valid JSON object and nothing else. "
                    "Do not use markdown fences. Do not add trailing commas. If you ran out of "
                    "tokens, produce a shorter but complete object this time."
                )
                if last_raw:
                    repair += f"\nPrevious response excerpt: {truncate(last_raw, 500)}"
            try:
                raw = await self._complete(system, base_prompt + repair)
                last_raw = raw
                candidates = extract_json_candidates(raw)
                if not candidates:
                    raise ValueError(
                        f"no complete or repairable JSON object found: {truncate(raw, 240)}"
                    )
                validation_errors: list[str] = []
                for candidate in candidates:
                    try:
                        data = schema.model_validate(candidate.data)
                    except ValidationError as exc:
                        validation_errors.append(truncate(str(exc), 600))
                        continue
                    latency = int((time.perf_counter() - started) * 1000)
                    logger.info(
                        "LLM[%s] %s -> %s (%dms, attempt %d, candidates %d%s)",
                        self.config.provider,
                        agent,
                        schema.__name__,
                        latency,
                        attempt,
                        len(candidates),
                        ", repaired" if candidate.repaired else "",
                    )
                    return StructuredResult(
                        data=data,
                        provider=self.config.provider,
                        model=self.config.model,
                        latency_ms=latency,
                        is_mock=False,
                        attempts=attempt,
                        meta={
                            "json_candidates": len(candidates),
                            "json_repaired": candidate.repaired,
                        },
                    )
                raise ValueError(
                    truncate("; ".join(validation_errors) or "no candidate matched the schema", 900)
                )
            except Exception as exc:  # noqa: BLE001 - provider errors are surfaced below
                last_error = exc
                logger.warning(
                    "LLM attempt %d/%d failed for %s (%s): %s",
                    attempt,
                    attempts,
                    schema.__name__,
                    self.config.display_name,
                    exc,
                )
        raise LLMError(
            f"LLM did not return valid {schema.__name__} after {attempts} attempts: {last_error}",
            details={
                "provider": self.config.provider,
                "model": self.config.model,
                "response_excerpt": truncate(last_raw, 600),
            },
        )

    async def text(self, *, system: str, user: str) -> str:
        if self.config.is_mock:
            return MockLLM().text(system=system, user=user)
        return await self._complete(system, user)

    async def probe(self) -> dict[str, Any]:
        started = time.perf_counter()
        if self.config.is_mock:
            return {
                "ok": True,
                "provider": "mock",
                "model": self.config.model,
                "latency_ms": 1,
                "sample": "Mock provider active — no external model calls are made.",
            }
        client = ChatOpenAI(
            model=self.config.model,
            api_key=self.config.api_key or "not-needed",
            base_url=self.config.base_url or None,
            temperature=0.0,
            max_tokens=64,
            timeout=min(self.config.timeout, 45),
            max_retries=0,
        )
        response = await client.ainvoke(
            [HumanMessage(content="Reply with the single word: ready")]
        )
        content = response.content if isinstance(response.content, str) else str(response.content)
        return {
            "ok": True,
            "provider": self.config.provider,
            "model": self.config.model,
            "latency_ms": int((time.perf_counter() - started) * 1000),
            "sample": content.strip()[:200],
        }
