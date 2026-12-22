from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.health import readiness_checks
from app.api.v1 import routers
from app.config import get_settings
from app.db import engine
from app.events.consumer import consumer
from app.events.publisher import publisher
from famtasks_common import create_app


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    await publisher.connect()
    await consumer.start()
    try:
        yield
    finally:
        await consumer.stop()
        await publisher.close()
        await engine.dispose()


app = create_app(
    get_settings(),
    api_prefix="/api/calendar",
    routers=routers,
    readiness_checks=readiness_checks,
    lifespan=lifespan,
)
