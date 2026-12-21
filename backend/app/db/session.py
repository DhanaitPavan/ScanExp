import asyncio
from collections.abc import AsyncGenerator
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import get_settings

_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def _build_engine(database_url: str, echo: bool, pool_size: int, max_overflow: int) -> AsyncEngine:
    kwargs: dict[str, Any] = {
        "echo": echo,
        "pool_pre_ping": True,
    }
    if not database_url.startswith("sqlite"):
        kwargs["pool_size"] = pool_size
        kwargs["max_overflow"] = max_overflow
        # Disable asyncpg prepared statement cache for PgBouncer transaction poolers (e.g. Supabase :6543)
        if ":6543/" in database_url or "pooler.supabase.com" in database_url:
            kwargs["connect_args"] = {"statement_cache_size": 0}
    return create_async_engine(database_url, **kwargs)


def get_engine() -> AsyncEngine:
    global _engine
    if _engine is None:
        settings = get_settings()
        _engine = _build_engine(
            settings.database_url,
            settings.database_echo,
            settings.database_pool_size,
            settings.database_max_overflow,
        )
    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    global _session_factory
    if _session_factory is None:
        _session_factory = async_sessionmaker(
            bind=get_engine(),
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
        )
    return _session_factory


def configure_database(database_url: str, echo: bool = False) -> None:
    """Override the database engine (used by automated tests)."""
    global _engine, _session_factory
    _engine = _build_engine(database_url, echo=echo, pool_size=5, max_overflow=5)
    _session_factory = async_sessionmaker(
        bind=_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )


async def dispose_engine() -> None:
    global _engine, _session_factory
    if _engine is not None:
        await _engine.dispose()
        _engine = None
        _session_factory = None


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    factory = get_session_factory()
    async with factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


async def check_database_health(timeout_seconds: float = 3.0) -> tuple[bool, str | None]:
    """Ping PostgreSQL with a short timeout without leaking credentials."""
    try:
        engine = get_engine()

        async def _ping() -> None:
            async with engine.connect() as conn:
                await conn.execute(text("SELECT 1"))

        await asyncio.wait_for(_ping(), timeout=timeout_seconds)
        return True, None
    except asyncio.TimeoutError:
        return False, "TimeoutError"
    except Exception as exc:  # pragma: no cover - depends on external DB state
        return False, exc.__class__.__name__
