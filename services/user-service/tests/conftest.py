import os
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

# Settings are read at import time: set env before importing the app.
os.environ.setdefault("JWT_SECRET", "test-secret-" + "x" * 32)

from app.main import app


@pytest.fixture
def client() -> Iterator[TestClient]:
    # No `with`: lifespan (RabbitMQ connection) does not run, tests need no infrastructure.
    yield TestClient(app)
