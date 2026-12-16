from __future__ import annotations

import ast
import hashlib
import json
import re
import unicodedata
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

TRACKING_PARAMS = {
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content",
    "utm_id", "gclid", "fbclid", "mc_cid", "mc_eid", "ref", "ref_src",
    "ref_url", "igshid", "s", "spm",
}


def utcnow() -> datetime:
    return datetime.now(UTC)


def as_utc(value: datetime | None) -> datetime | None:
    """SQLite returns naive datetimes even for timezone=True columns."""
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def iso_now() -> str:
    return utcnow().isoformat()


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def stable_hash(value: Any) -> str:
    return sha256_text(json.dumps(value, sort_keys=True, default=str))


def draft_content_hash(
    platform: str | None,
    title: str | None,
    body: str | None,
    hashtags: list[str] | None,
    cta: str | None,
) -> str:
    """Hash the *current* content of a draft.

    Derived from the fields themselves rather than a cached column so that an
    out-of-band edit invalidates any approval that pinned the old content.
    """
    tags = "|".join(hashtags or [])
    return sha256_text(
        f"{(platform or '').lower()}|{title or ''}|{(body or '').strip()}|{tags}|{cta or ''}"
    )


def canonicalize_url(url: str) -> str:
    """Normalise a URL for deduplication.

    Removes fragments, tracking parameters, default ports, trailing slashes and
    sorts the query string. The content hash is still used as the source of
    truth, because the same canonical URL can change over time.
    """
    try:
        parsed = urlparse(url.strip())
    except ValueError:
        return url.strip()
    scheme = (parsed.scheme or "https").lower()
    if scheme not in ("http", "https"):
        scheme = "https"
    host = (parsed.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    port = parsed.port
    netloc = host
    if port and not ((scheme == "http" and port == 80) or (scheme == "https" and port == 443)):
        netloc = f"{host}:{port}"
    path = re.sub(r"/+", "/", parsed.path or "/")
    if path != "/":
        path = path.rstrip("/")
    query_pairs = [
        (k, v) for k, v in parse_qsl(parsed.query, keep_blank_values=True)
        if k.lower() not in TRACKING_PARAMS and not k.lower().startswith("utm_")
    ]
    query = urlencode(sorted(query_pairs))
    return urlunparse((scheme, netloc, path, "", query, ""))


def slugify(value: str, max_length: int = 60) -> str:
    value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    value = re.sub(r"[^a-zA-Z0-9]+", "-", value).strip("-").lower()
    return (value[:max_length].strip("-") or "item")


def truncate(value: str | None, length: int = 600) -> str:
    if not value:
        return ""
    value = value.strip()
    return value if len(value) <= length else value[: length - 1].rstrip() + "…"


@dataclass
class JsonCandidate:
    """A JSON object recovered from an LLM response."""

    data: dict[str, Any]
    repaired: bool = False


def _strip_json_fences(text: str) -> str:
    """Remove markdown code fences, including unclosed/truncated ones."""
    text = re.sub(r"^\s*```(?:json|JSON)?\s*\n?", "", text or "")
    text = re.sub(r"\n?```\s*$", "", text)
    return text.strip()


def _escape_control_chars_in_strings(text: str) -> str:
    """Escape literal newlines/tabs that appear inside JSON string values."""
    output: list[str] = []
    in_string = False
    escape = False
    for char in text:
        if in_string:
            if escape:
                output.append(char)
                escape = False
            elif char == "\\":
                output.append(char)
                escape = True
            elif char == '"':
                output.append(char)
                in_string = False
            elif char == "\n":
                output.append("\\n")
            elif char == "\r":
                output.append("\\r")
            elif char == "\t":
                output.append("\\t")
            else:
                output.append(char)
        else:
            output.append(char)
            if char == '"':
                in_string = True
    return "".join(output)


def _scan_json_objects(text: str) -> list[tuple[str, list[str]]]:
    """Find balanced JSON objects; for truncated ones return their open brackets."""
    found: list[tuple[str, list[str]]] = []
    for start, char in enumerate(text):
        if char != "{":
            continue
        stack: list[str] = []
        in_string = False
        escape = False
        closed = False
        for idx in range(start, len(text)):
            current = text[idx]
            if in_string:
                if escape:
                    escape = False
                elif current == "\\":
                    escape = True
                elif current == '"':
                    in_string = False
                continue
            if current == '"':
                in_string = True
            elif current in "{[":
                stack.append(current)
            elif current in "}]":
                if not stack:
                    break
                opener = stack.pop()
                if (opener == "{" and current != "}") or (opener == "[" and current != "]"):
                    break
                if not stack:
                    found.append((text[start : idx + 1], []))
                    closed = True
                    break
        if not closed and stack:
            found.append((text[start:], stack))
    return found


def _repair_json_fragment(fragment: str, stack: list[str]) -> list[str]:
    """Build plausible complete JSON strings from a truncated fragment."""
    text = _escape_control_chars_in_strings(fragment.strip())
    in_string = False
    escape = False
    for char in text:
        if in_string:
            if escape:
                escape = False
            elif char == "\\":
                escape = True
            elif char == '"':
                in_string = False
        elif char == '"':
            in_string = True
    if in_string:
        text += '"'

    # A dangling bare key such as `, "topic"` has no value and must be dropped.
    without_dangling_key = re.sub(
        r',\s*"[^"\\]*(?:\\.[^"\\]*)*"\s*$', "", text
    )
    variants: list[str] = []
    for base in (text, without_dangling_key):
        cleaned = re.sub(r",\s*([}\]])", r"\1", base)
        cleaned = re.sub(r",\s*$", "", cleaned)
        cleaned = re.sub(r":\s*$", "", cleaned)
        closers = "".join("}" if opener == "{" else "]" for opener in reversed(stack))
        variant = cleaned + closers
        variant = re.sub(r",\s*([}\]])", r"\1", variant)
        if variant not in variants:
            variants.append(variant)
    return variants


def _parse_json_fragment(fragment: str) -> dict[str, Any] | None:
    try:
        parsed = json.loads(fragment)
    except (json.JSONDecodeError, ValueError):
        # Handles Python-style literals such as single quotes and trailing commas.
        try:
            parsed = ast.literal_eval(fragment)
        except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError):
            return None
    return parsed if isinstance(parsed, dict) else None


def extract_json_candidates(raw: str) -> list[JsonCandidate]:
    """Recover every JSON object from an LLM response, repairing truncation.

    Models frequently wrap JSON in markdown, append commentary, or hit the
    output token limit mid-object. This function returns all usable objects so
    callers can validate each against the expected schema instead of failing on
    the first malformed one.
    """
    if not raw or not raw.strip():
        return []
    text = _strip_json_fences(raw)
    candidates: list[JsonCandidate] = []
    seen: set[str] = set()

    direct = _parse_json_fragment(text)
    if direct is not None:
        candidates.append(JsonCandidate(data=direct, repaired=False))
        seen.add(json.dumps(direct, sort_keys=True, default=str))

    for fragment, stack in _scan_json_objects(text):
        cleaned = re.sub(r",\s*([}\]])", r"\1", _escape_control_chars_in_strings(fragment))
        variants = [(fragment, False)]
        if cleaned != fragment:
            variants.append((cleaned, True))
        if stack:
            variants.extend((item, True) for item in _repair_json_fragment(fragment, stack))
        for variant, repaired in variants:
            parsed = _parse_json_fragment(variant)
            if parsed is None:
                continue
            key = json.dumps(parsed, sort_keys=True, default=str)
            if key in seen:
                continue
            seen.add(key)
            candidates.append(JsonCandidate(data=parsed, repaired=repaired))
    return candidates


def extract_json_object(raw: str) -> dict[str, Any]:
    """Best-effort extraction of the first usable JSON object in a response."""
    candidates = extract_json_candidates(raw)
    if not candidates:
        raise ValueError("unbalanced JSON object in response: no parseable object found")
    return candidates[0].data


def split_sentences(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"(?<=[.!?])\s+", text or "") if part.strip()]


def dedupe_preserve_order(items: list[str]) -> list[str]:
    seen: set[str] = set()
    output: list[str] = []
    for item in items:
        key = item.strip().lower()
        if key and key not in seen:
            seen.add(key)
            output.append(item.strip())
    return output
