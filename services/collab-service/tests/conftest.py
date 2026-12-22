import os
import uuid
from collections.abc import AsyncIterator, Iterator

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

# Settings are read at import time: set env before importing the app.
os.environ.setdefault("JWT_SECRET", "test-secret-" + "x" * 32)

from app.config import get_settings
from app.db import get_session
from app.events.publisher import publisher
from app.main import app
from app.models import Base
from app.realtime import hub
from famtasks_common.auth import create_access_token
from famtasks_common.events import EventEnvelope

# JSONB and arrays need real Postgres. Locally: `docker compose up -d postgres`
# (credentials from .env.example); CI starts a postgres service and sets the variable.
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://postgres:postgres-dev-password@127.0.0.1:5432/famtasks",
)
TEST_SCHEMA = "collab_service_test"


@pytest.fixture(autouse=True)
def events(monkeypatch: pytest.MonkeyPatch) -> list[EventEnvelope]:
    published: list[EventEnvelope] = []

    async def publish(event: EventEnvelope) -> None:
        published.append(event)

    monkeypatch.setattr(publisher, "publish", publish)
    return published


@pytest.fixture
def sent(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, dict, set | None]]:
    """WebSocket messages sent through the hub: (type, data, only)."""
    messages: list[tuple[str, dict, set | None]] = []

    async def send(_family_id: uuid.UUID, message_type: str, data: dict, *, only=None) -> None:
        messages.append((message_type, data, set(only) if only is not None else None))

    monkeypatch.setattr(hub, "send", send)
    return messages


@pytest.fixture
def client() -> Iterator[TestClient]:
    # No `with`: lifespan (RabbitMQ connection) does not run, tests need no infrastructure.
    yield TestClient(app)


@pytest.fixture
async def sessions() -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(
        TEST_DATABASE_URL,
        poolclass=NullPool,
        connect_args={"server_settings": {"search_path": TEST_SCHEMA}},
    )
    async with engine.begin() as conn:
        await conn.execute(text(f"DROP SCHEMA IF EXISTS {TEST_SCHEMA} CASCADE"))
        await conn.execute(text(f"CREATE SCHEMA {TEST_SCHEMA}"))
        await conn.run_sync(Base.metadata.create_all)
    try:
        yield async_sessionmaker(engine, expire_on_commit=False)
    finally:
        await engine.dispose()


@pytest.fixture
async def api(sessions: async_sessionmaker[AsyncSession]) -> AsyncIterator[httpx.AsyncClient]:
    # httpx runs the app in the test's own event loop, which asyncpg connections require
    # (TestClient would run it in a separate thread and loop).
    async def override() -> AsyncIterator[AsyncSession]:
        async with sessions() as session:
            yield session

    app.dependency_overrides[get_session] = override
    transport = httpx.ASGITransport(app=app)
    try:
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            yield client
    finally:
        app.dependency_overrides.pop(get_session, None)


def auth(user_id: uuid.UUID, family_id: uuid.UUID | None, role: str = "member") -> dict[str, str]:
    claims = {"familyId": str(family_id), "role": role} if family_id else {}
    token = create_access_token(user_id, get_settings(), **claims)
    return {"Authorization": f"Bearer {token}"}
