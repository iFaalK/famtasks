import os
from collections.abc import AsyncIterator, Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

# Settings are read at import time: set env before importing the app.
os.environ.setdefault("JWT_SECRET", "test-secret-" + "x" * 32)

from app.db import get_session
from app.events.publisher import publisher
from app.main import app
from app.models import Base
from famtasks_common.events import EventEnvelope


@pytest.fixture(autouse=True)
def cheap_password_hashing(monkeypatch: pytest.MonkeyPatch) -> None:
    """Real scrypt cost takes ~0.7 s per hash; tests only need the logic."""
    monkeypatch.setattr("app.security._N", 2**4)


@pytest.fixture(autouse=True)
def events(monkeypatch: pytest.MonkeyPatch) -> list[EventEnvelope]:
    published: list[EventEnvelope] = []

    async def publish(event: EventEnvelope) -> None:
        published.append(event)

    monkeypatch.setattr(publisher, "publish", publish)
    return published


@pytest.fixture
def client() -> Iterator[TestClient]:
    # No `with`: lifespan (RabbitMQ connection) does not run, tests need no infrastructure.
    yield TestClient(app)


@pytest.fixture
async def db_client() -> AsyncIterator[TestClient]:
    """Client backed by an in-memory SQLite database, fresh for each test."""
    engine = create_async_engine(
        "sqlite+aiosqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    sessions = async_sessionmaker(engine, expire_on_commit=False)

    async def override() -> AsyncIterator[AsyncSession]:
        async with sessions() as session:
            yield session

    app.dependency_overrides[get_session] = override
    try:
        yield TestClient(app, base_url="http://testserver")
    finally:
        app.dependency_overrides.pop(get_session, None)
        await engine.dispose()
