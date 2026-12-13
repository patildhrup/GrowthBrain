from __future__ import annotations

import asyncio
import ipaddress
import logging
import re
import socket
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup
from pydantic import BaseModel, Field, HttpUrl

from app.core.config import settings
from app.core.errors import ToolExecutionError
from app.core.utils import canonicalize_url, sha256_text
from app.tools.base import ToolContext, ToolDefinition, ToolRegistry, ToolResult
from app.tools.permissions import ALL_READ_AGENTS

logger = logging.getLogger(__name__)

USER_AGENT = "GrowthBrainResearchBot/1.0 (+https://github.com/growthbrain; polite crawler)"


def _is_private_ip(host: str) -> bool:
    try:
        addresses = socket.getaddrinfo(host, None)
    except socket.gaierror as exc:
        raise ToolExecutionError(f"Could not resolve host '{host}'") from exc
    for family, _, _, _, sockaddr in addresses:
        ip = ipaddress.ip_address(sockaddr[0])
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_multicast
            or ip.is_reserved
            or ip.is_unspecified
        ):
            return True
    return False


async def assert_public_url(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise ToolExecutionError("Only http(s) URLs may be fetched")
    if not parsed.hostname:
        raise ToolExecutionError("URL has no hostname")
    if parsed.hostname.lower() in ("localhost", "metadata.google.internal"):
        raise ToolExecutionError("Private network addresses are blocked")
    if await asyncio.to_thread(_is_private_ip, parsed.hostname):
        raise ToolExecutionError("Private network addresses are blocked (SSRF protection)")


def extract_page(html: str, url: str) -> dict[str, Any]:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript", "iframe", "svg", "form"]):
        tag.decompose()
    title = ""
    if soup.title and soup.title.string:
        title = soup.title.string.strip()
    if not title:
        h1 = soup.find("h1")
        title = h1.get_text(" ", strip=True) if h1 else urlparse(url).netloc
    description = ""
    meta = soup.find("meta", attrs={"name": re.compile("^description$", re.I)})
    if meta and meta.get("content"):
        description = str(meta["content"]).strip()
    published = None
    for key in ("article:published_time", "datePublished", "og:updated_time"):
        tag = soup.find("meta", attrs={"property": key}) or soup.find("meta", attrs={"name": key})
        if tag and tag.get("content"):
            published = str(tag["content"])[:64]
            break
    # Prefer semantic containers, then paragraphs.
    candidates = soup.select("article, main")
    container = max(candidates, key=lambda node: len(node.get_text()), default=soup.body or soup)
    chunks: list[str] = []
    for node in container.find_all(["h1", "h2", "h3", "p", "li", "blockquote"]):
        text = node.get_text(" ", strip=True)
        if len(text) < 25:
            continue
        prefix = "## " if node.name in ("h2", "h3") else ""
        chunks.append(prefix + text)
        if sum(len(chunk) for chunk in chunks) > 14000:
            break
    text = "\n\n".join(chunks).strip() or container.get_text(" ", strip=True)[:12000]
    text = re.sub(r"\n{3,}", "\n\n", text)
    return {
        "url": url,
        "canonical_url": canonicalize_url(url),
        "title": title[:500],
        "description": description[:1000],
        "text": text[:16000],
        "published_at": published,
        "content_hash": sha256_text(f"{title}\n{text}"),
        "fetched_at": datetime.now(UTC).isoformat(),
        "word_count": len(text.split()),
    }


class FetchPageInput(BaseModel):
    url: HttpUrl
    include_full_text: bool = Field(default=False, description="Return the full extracted text (up to 16k chars)")


async def _fetch_page(args: BaseModel, ctx: ToolContext) -> ToolResult:
    payload = args  # type: FetchPageInput
    url = str(payload.url)
    if settings.mock_external_apis:
        result = {
            "url": url,
            "canonical_url": canonicalize_url(url),
            "title": f"Mock page: {urlparse(url).netloc}",
            "description": "Synthetic page returned because MOCK_EXTERNAL_APIS is enabled.",
            "text": (
                "This is a deterministic mock page used for offline development. It contains no "
                "real-world claims. Replace the mock flag with live search/fetch results before "
                "using this content in a production decision."
            ),
            "published_at": None,
            "content_hash": sha256_text(url + "mock-page"),
            "fetched_at": datetime.now(UTC).isoformat(),
            "word_count": 50,
            "is_mock": True,
        }
        return ToolResult(data=result, preview=result["title"], is_mock=True)

    await assert_public_url(url)
    try:
        async with httpx.AsyncClient(
            timeout=settings.fetch_timeout_seconds,
            follow_redirects=True,
            headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml"},
        ) as client:
            async with client.stream("GET", url) as response:
                response.raise_for_status()
                content_type = response.headers.get("content-type", "")
                if "text/html" not in content_type and "application/xhtml" not in content_type:
                    raise ToolExecutionError(f"Unsupported content type: {content_type}")
                chunks = []
                size = 0
                async for chunk in response.aiter_bytes():
                    size += len(chunk)
                    if size > settings.fetch_max_bytes:
                        break
                    chunks.append(chunk)
                final_url = str(response.url)
        html = b"".join(chunks).decode("utf-8", errors="replace")
    except httpx.HTTPStatusError as exc:
        raise ToolExecutionError(f"Fetch failed with HTTP {exc.response.status_code}") from exc
    except httpx.HTTPError as exc:
        raise ToolExecutionError(f"Fetch failed: {exc}") from exc

    result = extract_page(html, final_url)
    if not payload.include_full_text:
        result["text"] = result["text"][:1500]
    return ToolResult(
        data=result,
        preview=f"{result['title']} ({result['word_count']} words)",
        meta={"content_hash": result["content_hash"], "canonical_url": result["canonical_url"]},
    )


def register_web_tools(registry: ToolRegistry) -> None:
    registry.register(
        ToolDefinition(
            name="fetch_webpage",
            description=(
                "Fetch and extract the readable content of a public web page. Returns title, "
                "canonical URL, published date and a content hash for change detection. "
                "Private/loopback addresses are blocked."
            ),
            input_schema=FetchPageInput,
            executor=_fetch_page,
            permissions=ALL_READ_AGENTS,
            category="web",
            timeout_seconds=settings.fetch_timeout_seconds + 5,
        )
    )
