"""
Async SQLAlchemy engine/session setup.

Uses NullPool deliberately: on Vercel's serverless Python runtime each
request may be served by a different (or freshly cold-started) function
instance, so a persistent connection pool held in process memory can end up
handing out connections that are already dead from a previous invocation.
NullPool opens a fresh connection per request and closes it afterward, which
is slower than real pooling but correct for this deployment target. If this
ever moves to a long-running server (not serverless), swap NullPool for the
default QueuePool.
"""
from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.pool import NullPool

from app.config import get_settings

settings = get_settings()

engine = create_async_engine(
    settings.async_database_url,
    poolclass=NullPool,
    pool_pre_ping=True,
    echo=False,
    # Render's managed Postgres requires TLS on external connections.
    connect_args={"ssl": "require"},
)

AsyncSessionLocal = async_sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)


class Base(DeclarativeBase):
    pass


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        yield session
