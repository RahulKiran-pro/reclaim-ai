"""PostgreSQL SQLAlchemy 2.0 async engine, URL normalization, and health checks."""

from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine


def normalize_database_url(database_url: str) -> str:
    """Normalize Render/Heroku/standard PostgreSQL URLs to SQLAlchemy psycopg3 driver form."""
    raw = (database_url or "").strip()
    if not raw:
        raise ValueError("DATABASE_URL must not be empty when using postgres storage backend.")

    if raw.startswith("postgres://"):
        raw = "postgresql+psycopg://" + raw[len("postgres://") :]
    elif raw.startswith("postgresql://"):
        raw = "postgresql+psycopg://" + raw[len("postgresql://") :]
    elif raw.startswith("postgresql+psycopg2://"):
        raw = "postgresql+psycopg://" + raw[len("postgresql+psycopg2://") :]

    # Normalize sslmode if needed without leaking credentials
    parts = urlsplit(raw)
    if parts.query:
        query_items = parse_qsl(parts.query, keep_blank_values=True)
        raw = urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query_items), parts.fragment))
    return raw


def create_db_engine(
    database_url: str,
    *,
    pool_size: int = 5,
    max_overflow: int = 5,
    pool_recycle: int = 1800,
    echo: bool = False,
) -> AsyncEngine:
    """Create a bounded SQLAlchemy 2.0 async engine with connection health pre-ping."""
    normalized = normalize_database_url(database_url)
    return create_async_engine(
        normalized,
        pool_pre_ping=True,
        pool_size=pool_size,
        max_overflow=max_overflow,
        pool_recycle=pool_recycle,
        echo=echo,
    )


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Create an async session factory safe for concurrent FastAPI requests."""
    return async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False, autoflush=False)


async def check_database_connectivity(engine: AsyncEngine) -> bool:
    """Verify live database connectivity using a lightweight parameterized SELECT 1."""
    async with engine.connect() as conn:
        result = await conn.execute(text("SELECT 1"))
        return result.scalar_one() == 1
