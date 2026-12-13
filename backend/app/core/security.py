from __future__ import annotations

from fastapi import Header, HTTPException, status

from app.core.config import settings


async def optional_api_key(x_api_key: str | None = Header(default=None)) -> None:
    """Optional API-key gate.

    The product intentionally ships without user authentication (single demo
    workspace). Operators can set ``API_KEY`` to protect the API; when it is
    unset the local development experience stays frictionless. Secrets are
    always compared on the server, never shipped to the browser.
    """
    if not settings.api_key:
        return
    if x_api_key != settings.api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing X-API-Key header",
        )
