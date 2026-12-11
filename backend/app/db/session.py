"""SQLAlchemy engine, session factory and FastAPI DB dependency.

The schema itself is owned by Supabase CLI migrations (supabase/migrations).
SQLAlchemy models will mirror those tables; never call Base.metadata.create_all().
"""

from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.core.config import get_settings

_settings = get_settings()

engine = create_async_engine(
    _settings.database_url,
    pool_pre_ping=True,  # drop dead pooled connections (pooler may close idle ones)
    pool_size=_settings.db_pool_size,
    max_overflow=_settings.db_max_overflow,
    pool_recycle=300,
)

SessionLocal = async_sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    """Base class for ORM models (added in Phase 1)."""


async def get_db() -> AsyncIterator[AsyncSession]:
    """Yield an async session per request; roll back on error, always close."""
    async with SessionLocal() as db:
        try:
            yield db
        except Exception:
            await db.rollback()
            raise
