"""Async database connection and session management."""
from contextlib import asynccontextmanager
from typing import AsyncIterator, Generator
from pydantic_settings import BaseSettings

import psycopg2
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker


class DatabaseSettings(BaseSettings):
    """Database connection settings loaded from environment variables."""

    DATABASE_URL: str = "postgresql+asyncpg://user:password@localhost/medical_assistant"


settings = DatabaseSettings()


engine = create_async_engine(settings.DATABASE_URL, echo=False)
AsyncSessionLocal = sessionmaker(
    engine, class_=AsyncSession, expire_on_commit=False, autocommit=False, autoflush=False
)


@asynccontextmanager
async def get_db() -> AsyncIterator[AsyncSession]:
    """Dependency for getting database sessions."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


def init_db() -> None:
    """Initialize database tables."""
    pass  # In production, use Alembic for migrations
