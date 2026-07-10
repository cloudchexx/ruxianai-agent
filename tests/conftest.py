"""Shared test fixtures for MammoCoPilot.

Sets up an in-memory SQLite database (via aiosqlite) with automatic
table creation/teardown per test, and overrides the FastAPI ``get_db``
dependency so all endpoint tests use the test database.
"""

from __future__ import annotations

import os
from unittest.mock import patch

# ── Critical: override DATABASE_URL before ANY backend module is imported ──
# ``backend/db/session.py`` creates the engine at module level using
# ``settings.DATABASE_URL``.  We redirect it to SQLite so the tests can run
# without a real PostgreSQL instance (no asyncpg needed locally).
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")

# ``backend/db/session.py`` also passes ``pool_size=10`` and ``max_overflow=5``
# to ``create_async_engine`` — these are PostgreSQL-specific pool args that
# the SQLite dialect rejects.  We intercept the call to strip them.
from sqlalchemy.ext.asyncio import create_async_engine as _real_create_async_engine


def _sqlite_create_async_engine(url, **kw):
    url_str = str(url)
    if "sqlite" in url_str:
        kw.pop("pool_size", None)
        kw.pop("max_overflow", None)
    return _real_create_async_engine(url, **kw)


_patcher = patch(
    "sqlalchemy.ext.asyncio.create_async_engine",
    new=_sqlite_create_async_engine,
)
_patcher.start()

# ── Now safe to import backend modules ────────────────────────────────────

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import DateTime, event, pool
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend.api.dependencies import get_db
from backend.db.base import Base
from backend.main import app
from backend.models import *  # noqa: F401, F403 — ensure all models are loaded

# ---------------------------------------------------------------------------
# In-memory SQLite engine — shared across all fixtures via StaticPool
# ---------------------------------------------------------------------------
TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"

engine = create_async_engine(
    TEST_DATABASE_URL,
    echo=False,
    connect_args={"check_same_thread": False},
    poolclass=pool.StaticPool,
)

TestSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


# ---------------------------------------------------------------------------
# Adapt PostgreSQL-specific DDL for SQLite
# ---------------------------------------------------------------------------
@event.listens_for(Base.metadata, "before_create")
def _sqlite_compatible_ddl(target, connection, **kw):
    """Replace PostgreSQL-only constructs before creating tables on SQLite.

    * Removes ``server_default=text("gen_random_uuid()")`` from UUID columns
      (SQLite has no ``gen_random_uuid()``).
    * Strips ``timezone=True`` from ``DateTime`` columns (SQLite stores naive
      datetimes).
    """
    if connection.engine.dialect.name == "sqlite":
        for table in target.tables.values():
            for col in table.columns:
                # -- UUID columns: remove gen_random_uuid() server_default --
                if isinstance(col.type, PG_UUID):
                    if col.server_default is not None:
                        raw = str(col.server_default.arg).lower()
                        if "gen_random_uuid" in raw:
                            col.server_default = None

                # -- DateTime columns: drop timezone awareness for SQLite --
                if isinstance(col.type, DateTime) and col.type.timezone:
                    col.type = DateTime(timezone=False)


# ---------------------------------------------------------------------------
# Per-test table lifecycle
# ---------------------------------------------------------------------------
@pytest_asyncio.fixture(autouse=True)
async def setup_db():
    """Create all tables before each test, drop after."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


# ---------------------------------------------------------------------------
# Dependency override for FastAPI endpoints
# ---------------------------------------------------------------------------
async def override_get_db():
    """Override the ``get_db`` dependency to use the test database."""
    async with TestSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------
@pytest_asyncio.fixture
async def client():
    """Async HTTP test client with overridden DB dependency.

    Usage::

        async def test_health(client):
            response = await client.get("/api/v1/health")
    """
    app.dependency_overrides[get_db] = override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def db_session():
    """Direct async DB session for service-level tests.

    Usage::

        async def test_create_study(db_session):
            study = await create_study(db_session, ...)
    """
    async with TestSessionLocal() as session:
        yield session
