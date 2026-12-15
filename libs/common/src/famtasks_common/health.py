"""/health (liveness: the process answers) and /ready (readiness: dependencies are reachable).

A readiness check is an async callable that raises when its dependency is not usable.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Mapping

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

ReadinessCheck = Callable[[], Awaitable[None]]

CHECK_TIMEOUT_SECONDS = 2.0


def database_check(engine: AsyncEngine) -> ReadinessCheck:
    async def check() -> None:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))

    return check


def connection_check(client: object) -> ReadinessCheck:
    """For EventPublisher / EventConsumer (anything with ``is_connected``)."""

    async def check() -> None:
        if not getattr(client, "is_connected", False):
            raise ConnectionError("not connected")

    return check


async def _run(check: ReadinessCheck) -> str:
    try:
        await asyncio.wait_for(check(), CHECK_TIMEOUT_SECONDS)
    except Exception as exc:
        return f"error: {type(exc).__name__}"
    return "ok"


def build_health_router(service_name: str, checks: Mapping[str, ReadinessCheck]) -> APIRouter:
    router = APIRouter(tags=["health"])

    @router.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok", "service": service_name}

    @router.get("/ready")
    async def ready() -> JSONResponse:
        outcomes = await asyncio.gather(*(_run(check) for check in checks.values()))
        results = dict(zip(checks, outcomes, strict=True))
        is_ready = all(result == "ok" for result in results.values())
        return JSONResponse(
            {"status": "ready" if is_ready else "not_ready", "checks": results},
            status_code=200 if is_ready else 503,
        )

    return router
