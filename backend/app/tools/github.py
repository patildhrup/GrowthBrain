from __future__ import annotations

import logging
import re
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from pydantic import BaseModel, Field

from app.core.config import settings
from app.core.errors import ToolExecutionError
from app.tools.base import ToolContext, ToolDefinition, ToolRegistry, ToolResult
from app.tools.permissions import RESEARCH_AGENTS

logger = logging.getLogger(__name__)


class GitHubSearchInput(BaseModel):
    query: str = Field(min_length=2, max_length=200)
    language: str | None = Field(default=None, max_length=40)
    min_stars: int = Field(default=0, ge=0, le=1_000_000)
    sort: str = Field(default="stars", pattern="^(stars|forks|updated)$")
    max_results: int = Field(default=6, ge=1, le=15)


class GitHubRepoInput(BaseModel):
    repo: str = Field(min_length=3, max_length=200, description="owner/repository")


def _headers() -> dict[str, str]:
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "GrowthBrainResearch/1.0",
    }
    if settings.github_token:
        headers["Authorization"] = f"Bearer {settings.github_token}"
    return headers


def _mock_repos(query: str, max_results: int, language: str | None = None) -> list[dict[str, Any]]:
    language = language or "Python"
    now = datetime.now(UTC)
    base = re.sub(r"[^a-z0-9]+", "-", query.lower()).strip("-")[:32] or "research"
    repos = []
    for idx, (stars, forks) in enumerate([(18400, 2400), (6800, 820), (2100, 190), (740, 90)]):
        repos.append(
            {
                "full_name": f"mock-labs/{base}-{idx + 1}",
                "html_url": f"https://github.com/mock-labs/{base}-{idx + 1}",
                "description": f"Mock repository used for offline testing of '{query}'. Not a real project.",
                "stars": stars,
                "forks": forks,
                "open_issues": 30 + idx * 7,
                "language": language,
                "license": "MIT",
                "topics": ["mock", "agent", "research"],
                "updated_at": (now - timedelta(days=idx * 9)).isoformat(),
                "is_mock": True,
            }
        )
    return repos[:max_results]


async def _search_repos(args: BaseModel, ctx: ToolContext) -> ToolResult:
    payload = args  # type: GitHubSearchInput
    if settings.mock_external_apis:
        repos = _mock_repos(payload.query, payload.max_results, payload.language)
        return ToolResult(
            data={"query": payload.query, "is_mock": True, "repositories": repos},
            preview=f"{len(repos)} mock repositories",
            is_mock=True,
        )

    q = payload.query
    if payload.language:
        q += f" language:{payload.language}"
    if payload.min_stars:
        q += f" stars:>={payload.min_stars}"
    try:
        async with httpx.AsyncClient(
            timeout=settings.github_timeout_seconds, headers=_headers()
        ) as client:
            response = await client.get(
                f"{settings.github_api_base_url.rstrip('/')}/search/repositories",
                params={"q": q, "sort": payload.sort, "order": "desc", "per_page": payload.max_results},
            )
        if response.status_code == 403:
            reset = response.headers.get("x-ratelimit-reset", "unknown")
            raise ToolExecutionError(
                "GitHub rate limit reached (unauthenticated searches are limited). "
                f"Reset epoch: {reset}. Set GITHUB_TOKEN to raise the limit."
            )
        response.raise_for_status()
        payload_json = response.json()
    except httpx.HTTPStatusError as exc:
        raise ToolExecutionError(f"GitHub search failed with HTTP {exc.response.status_code}") from exc
    except httpx.HTTPError as exc:
        raise ToolExecutionError(f"GitHub search failed: {exc}") from exc

    repos = []
    for item in payload_json.get("items") or []:
        license_info = item.get("license") or {}
        repos.append(
            {
                "full_name": item.get("full_name"),
                "html_url": item.get("html_url"),
                "description": (item.get("description") or "")[:600],
                "stars": item.get("stargazers_count", 0),
                "forks": item.get("forks_count", 0),
                "open_issues": item.get("open_issues_count", 0),
                "language": item.get("language"),
                "license": license_info.get("spdx_id") if isinstance(license_info, dict) else None,
                "topics": item.get("topics", []),
                "updated_at": item.get("updated_at"),
                "is_mock": False,
            }
        )
    return ToolResult(
        data={"query": payload.query, "is_mock": False, "repositories": repos},
        preview=f"{len(repos)} repositories for '{payload.query}'",
    )


async def _repo_details(args: BaseModel, ctx: ToolContext) -> ToolResult:
    payload = args  # type: GitHubRepoInput
    if not re.match(r"^[\w.-]+/[\w.-]+$", payload.repo):
        raise ToolExecutionError("repo must be in owner/name form")
    if settings.mock_external_apis:
        return ToolResult(
            data={
                "full_name": payload.repo,
                "html_url": f"https://github.com/{payload.repo}",
                "is_mock": True,
                "description": "Mock repository details (offline mode).",
                "stars": 1200,
                "forks": 180,
                "open_issues": 22,
                "language": "Python",
                "license": "Apache-2.0",
                "topics": ["mock"],
                "updated_at": datetime.now(UTC).isoformat(),
                "default_branch": "main",
            },
            preview=f"Mock details for {payload.repo}",
            is_mock=True,
        )
    try:
        async with httpx.AsyncClient(
            timeout=settings.github_timeout_seconds, headers=_headers()
        ) as client:
            response = await client.get(
                f"{settings.github_api_base_url.rstrip('/')}/repos/{payload.repo}"
            )
            if response.status_code == 404:
                raise ToolExecutionError(f"GitHub repository '{payload.repo}' was not found")
            response.raise_for_status()
            item = response.json()
    except httpx.HTTPStatusError as exc:
        raise ToolExecutionError(f"GitHub repo lookup failed with HTTP {exc.response.status_code}") from exc
    except httpx.HTTPError as exc:
        raise ToolExecutionError(f"GitHub repo lookup failed: {exc}") from exc
    license_info = item.get("license") or {}
    data = {
        "full_name": item.get("full_name"),
        "html_url": item.get("html_url"),
        "description": item.get("description"),
        "stars": item.get("stargazers_count", 0),
        "forks": item.get("forks_count", 0),
        "open_issues": item.get("open_issues_count", 0),
        "subscribers": item.get("subscribers_count", 0),
        "language": item.get("language"),
        "license": license_info.get("spdx_id") if isinstance(license_info, dict) else None,
        "topics": item.get("topics", []),
        "updated_at": item.get("updated_at"),
        "pushed_at": item.get("pushed_at"),
        "created_at": item.get("created_at"),
        "default_branch": item.get("default_branch"),
        "archived": item.get("archived", False),
        "is_mock": False,
    }
    return ToolResult(
        data=data,
        preview=f"{data['full_name']} · {data['stars']}★ · updated {str(data['updated_at'])[:10]}",
    )


def register_github_tools(registry: ToolRegistry) -> None:
    registry.register(
        ToolDefinition(
            name="github_search_repos",
            description=(
                "Search GitHub repositories by keyword/language/star floor. Returns stars, forks, "
                "license, topics and last update. Uses GITHUB_TOKEN when configured."
            ),
            input_schema=GitHubSearchInput,
            executor=_search_repos,
            permissions=RESEARCH_AGENTS | {"research.ecosystem"},
            category="research",
            timeout_seconds=settings.github_timeout_seconds + 5,
        )
    )
    registry.register(
        ToolDefinition(
            name="github_repo_details",
            description="Fetch metadata for a single GitHub repository (owner/name).",
            input_schema=GitHubRepoInput,
            executor=_repo_details,
            permissions=RESEARCH_AGENTS | {"research.ecosystem"},
            category="research",
            timeout_seconds=settings.github_timeout_seconds + 5,
        )
    )
