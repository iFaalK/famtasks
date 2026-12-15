# FamTasks

A family to-do app: members create tasks, assign them to each other and see changes in real time.

Python 3.12 · FastAPI · PostgreSQL 16 · RabbitMQ 3 · React + TypeScript + Vite · NGINX ·
Prometheus + Grafana · Docker Compose.

See [docs/architecture.md](docs/architecture.md) and [docs/events.md](docs/events.md).

## Quick start

Requirements: Docker with Compose v2. For local Python work: [uv](https://docs.astral.sh/uv/).

```bash
cp .env.example .env
docker compose up -d --build     # or: make up
./scripts/smoke-test.sh          # or: make smoke
```

| URL | What |
|---|---|
| http://localhost | App (through nginx) |
| http://localhost/api/tasks/docs | OpenAPI of a service (same for `/api/users`, `/api/collab`, …) |
| http://127.0.0.1:8001 … 8005 | Services directly (user, task, collab, calendar, analytics) |
| http://127.0.0.1:15672 | RabbitMQ UI |
| http://127.0.0.1:9090 | Prometheus |
| http://127.0.0.1:3000 | Grafana |

The dev override (`docker-compose.override.yml`) mounts the code and runs uvicorn with reload.
CI and prod-like runs use `docker compose -f docker-compose.yml`.

Frontend with hot reload: `cd frontend && npm ci && npm run dev` (Vite proxies `/api` and `/ws` to
the gateway). `VITE_USE_MOCKS=true` runs it without a backend.

## Commands

`make help` lists everything. Main targets: `up`, `down`, `logs`, `ps`, `build`, `test`, `lint`,
`fmt`, `migrate`, `new-migration s=<service> m="message"`. Without make, run the same thing
directly, e.g. `cd services/task-service && uv sync && uv run pytest`.

Pre-commit hooks: `uvx pre-commit install`.

## Layout

```
libs/common/          famtasks_common: settings, logs, errors, auth, events, messaging, health, create_app
services/<name>/      app/ (api, models, schemas, events), migrations/, tests/
frontend/             React SPA
infra/                nginx, postgres init, rabbitmq definitions, prometheus, grafana
scripts/              smoke test, DB isolation check
docs/                 architecture, events, ADRs
```
