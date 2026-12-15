"""``create_app``: the FastAPI app every service starts from.

Wires JSON logging, the request id middleware, the error format, JWT verification,
/health and /ready (at the root and under the service's API prefix, since nginx does not strip
it), /metrics, and OpenAPI docs under the prefix.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from contextlib import AbstractAsyncContextManager

from fastapi import APIRouter, FastAPI
from prometheus_fastapi_instrumentator import Instrumentator

from famtasks_common.auth import verifier_from_settings
from famtasks_common.errors import install_error_handlers
from famtasks_common.health import ReadinessCheck, build_health_router
from famtasks_common.logs import configure_logging
from famtasks_common.middleware import RequestContextMiddleware
from famtasks_common.settings import BaseServiceSettings

Lifespan = Callable[[FastAPI], AbstractAsyncContextManager[None]]


def create_app(
    settings: BaseServiceSettings,
    *,
    api_prefix: str,
    routers: Sequence[APIRouter] = (),
    readiness_checks: Mapping[str, ReadinessCheck] | None = None,
    lifespan: Lifespan | None = None,
) -> FastAPI:
    configure_logging(settings.service_name, settings.log_level)

    app = FastAPI(
        title=settings.service_name,
        lifespan=lifespan,
        docs_url=f"{api_prefix}/docs",
        redoc_url=None,
        openapi_url=f"{api_prefix}/openapi.json",
    )
    app.state.settings = settings
    app.state.token_verifier = verifier_from_settings(settings)

    app.add_middleware(RequestContextMiddleware)
    install_error_handlers(app)

    health_router = build_health_router(settings.service_name, readiness_checks or {})
    app.include_router(health_router)
    app.include_router(health_router, prefix=api_prefix)
    for router in routers:
        app.include_router(router)

    Instrumentator(excluded_handlers=[r".*/health$", r".*/ready$", "/metrics"]).instrument(
        app
    ).expose(app, include_in_schema=False)

    return app
