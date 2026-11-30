# syntax=docker/dockerfile:1.7
# Build context is the repository root (libs/common is copied as a path dependency):
#   docker build -f services/analytics-service/Dockerfile .

ARG PYTHON_IMAGE=python:3.12-slim-bookworm
ARG UV_IMAGE=ghcr.io/astral-sh/uv:0.12.5
ARG SERVICE=analytics-service

FROM ${UV_IMAGE} AS uv

# ---------- builder: install locked dependencies into /opt/venv ----------
FROM ${PYTHON_IMAGE} AS builder
ARG SERVICE
COPY --from=uv /uv /uvx /bin/
ENV UV_COMPILE_BYTECODE=1     UV_LINK_MODE=copy     UV_PYTHON_DOWNLOADS=never     UV_PROJECT_ENVIRONMENT=/opt/venv

# Same relative layout as the repo, so "../../libs/common" in pyproject.toml resolves.
WORKDIR /src/services/${SERVICE}

# Dependencies first: this layer is rebuilt only when the lock file or libs/common change.
COPY libs/common /src/libs/common
COPY services/${SERVICE}/pyproject.toml services/${SERVICE}/uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv     uv sync --frozen --no-dev --no-install-project

COPY services/${SERVICE} ./
RUN --mount=type=cache,target=/root/.cache/uv     uv sync --frozen --no-dev

# ---------- runtime: no build tools, non-root ----------
FROM ${PYTHON_IMAGE} AS runtime
ARG SERVICE
ENV PYTHONDONTWRITEBYTECODE=1     PYTHONUNBUFFERED=1     PATH="/opt/venv/bin:${PATH}"     SERVICE_NAME=${SERVICE}

RUN groupadd --system --gid 10001 app  && useradd --system --uid 10001 --gid app --home-dir /nonexistent --shell /usr/sbin/nologin app

# Code and venv stay root-owned (read-only for the app user).
COPY --from=builder /opt/venv /opt/venv
COPY --from=builder /src /src

WORKDIR /src/services/${SERVICE}
USER app
EXPOSE 8000

HEALTHCHECK --interval=10s --timeout=3s --start-period=30s --retries=5   CMD ["python", "-c", "import sys, urllib.request; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2).status == 200 else 1)"]

# Apply migrations (skip with RUN_MIGRATIONS=false), then exec uvicorn as PID 1.
CMD ["sh", "-c", "set -e; if [ \"${RUN_MIGRATIONS:-true}\" = \"true\" ]; then alembic upgrade head; fi; exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips='*' --no-access-log --no-server-header"]
