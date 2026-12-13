from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from pathlib import Path

from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import BACKEND_DIR, settings
from app.core.utils import utcnow
from app.database.models import Base, LlmSetting, User

logger = logging.getLogger(__name__)


def _prepare_sqlite_path(url: str) -> None:
    if url.startswith("sqlite") and ":///" in url:
        raw_path = url.split(":///", 1)[1]
        if raw_path and raw_path != ":memory:" and not raw_path.startswith("file:"):
            path = Path(raw_path)
            if not path.is_absolute():
                path = BACKEND_DIR / path
            path.parent.mkdir(parents=True, exist_ok=True)


_prepare_sqlite_path(settings.database_url)

engine = create_async_engine(
    settings.database_url,
    echo=settings.db_echo,
    pool_pre_ping=True,
    future=True,
    # SQLite connections are cheap and event-loop bound; NullPool avoids
    # reusing a connection across loops in tests and background tasks.
    poolclass=NullPool if settings.database_url.startswith("sqlite") else None,
)

if settings.database_url.startswith("sqlite"):
    @event.listens_for(engine.sync_engine, "connect")
    def _sqlite_pragmas(dbapi_connection, _record):  # pragma: no cover - driver hook
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.close()


SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def get_session() -> AsyncIterator[AsyncSession]:
    async with SessionLocal() as session:
        yield session


async def init_db() -> None:
    """Create tables for local development and seed the demo workspace.

    Production deployments use ``database/schema.sql`` against Supabase/Postgres;
    ``create_all`` is deliberately idempotent so local SQLite works out of the
    box.
    """
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with SessionLocal() as session:
        result = await session.execute(select(User).where(User.email == settings.demo_user_email))
        user = result.scalar_one_or_none()
        if user is None:
            user = User(
                email=settings.demo_user_email,
                name=settings.demo_user_name,
                is_demo=True,
            )
            session.add(user)
            await session.flush()
            logger.info("Seeded demo workspace for %s", user.email)
        setting = (
            await session.execute(select(LlmSetting).where(LlmSetting.user_id == user.id))
        ).scalar_one_or_none()
        if setting is None:
            session.add(
                LlmSetting(
                    user_id=user.id,
                    provider=settings.llm_provider,
                    model=settings.resolved_llm_model,
                    base_url=settings.resolved_llm_base_url or None,
                    temperature=settings.llm_temperature,
                    max_tokens=settings.llm_max_tokens,
                )
            )
        await session.commit()


async def get_demo_user(session: AsyncSession) -> User:
    result = await session.execute(select(User).where(User.email == settings.demo_user_email))
    user = result.scalar_one_or_none()
    if user is None:
        user = User(email=settings.demo_user_email, name=settings.demo_user_name, is_demo=True)
        session.add(user)
        await session.commit()
        await session.refresh(user)
    return user


def touch_workflow(workflow, **values) -> None:
    for key, value in values.items():
        setattr(workflow, key, value)
    workflow.updated_at = utcnow()
