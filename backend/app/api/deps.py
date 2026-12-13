from __future__ import annotations

from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.base import get_session
from app.database.models import User
from app.core.config import settings
from app.database.base import get_demo_user


async def current_user(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> User:
    """The demo deployment has no login. Every request maps to one workspace.

    Secrets are still server-side only; the browser never receives provider keys.
    """
    return await get_demo_user(session)


CurrentUser = Annotated[User, Depends(current_user)]
