# FamTasks

A family to-do app: members create tasks, assign them to each other and see changes in real time.

Python 3.12 · FastAPI · PostgreSQL 16 · RabbitMQ 3 · React + TypeScript + Vite · NGINX ·
Prometheus + Grafana · Docker Compose · Kubernetes (k3s).

See [docs/architecture.md](docs/architecture.md), [docs/events.md](docs/events.md),
[docs/realtime.md](docs/realtime.md), [docs/calendar.md](docs/calendar.md) and
[docs/k3s.md](docs/k3s.md) (running on k3s).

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
| http://127.0.0.1:8001 … 8004 | Services directly (user, task, collab, calendar) |
| http://127.0.0.1:15672 | RabbitMQ UI |
| http://127.0.0.1:9090 | Prometheus |
| http://127.0.0.1:3000 | Grafana |

The dev override (`docker-compose.override.yml`) mounts the code and runs uvicorn with reload.
CI and prod-like runs use `docker compose -f docker-compose.yml`.

Frontend with hot reload: `cd frontend && npm ci && npm run dev` (Vite proxies `/api` and `/ws` to
the gateway). `VITE_USE_MOCKS=true` runs it without a backend.

### Google sign-in

`.env.example` (and `k3s/overlays/local/secrets.env.example`) already holds the project's shared
dev OAuth client, so "Sign in with Google" works on `http://localhost` right after
`cp .env.example .env`. If you created `.env` earlier, copy `GOOGLE_CLIENT_ID` and
`GOOGLE_CLIENT_SECRET` from the example. The client redirects only to
`http://localhost/api/users/auth/google/callback`, so open the app at exactly `http://localhost`
(port 80), not `127.0.0.1` or another port.

To use your own client instead, create an OAuth client of type "Web application" in Google Cloud
Console (APIs & Services → Credentials) with that redirect URI and put its id and secret into
`.env`. Empty values disable the button. A Google account whose email is already registered is
linked to that account.

## Commands

`make help` lists everything. Main targets: `up`, `down`, `logs`, `ps`, `build`, `test`, `lint`,
`fmt`, `migrate`, `new-migration s=<service> m="message"`; `k3s` (everything on a local k3s
cluster), `k3s-stop`, `k3s-start` ([docs/k3s.md](docs/k3s.md)). Without make, run the same thing
directly, e.g. `cd services/task-service && uv sync && uv run pytest`.

Pre-commit hooks: `uvx pre-commit install`.

## Layout

```
libs/common/          famtasks_common: settings, logs, errors, auth, db, schemas, events, messaging, migrations, health, create_app
services/<name>/      app/ (api, models, schemas, events), migrations/, tests/
frontend/             React SPA
infra/                nginx, postgres init, rabbitmq definitions, prometheus, grafana
k3s/                  Kustomize manifests for k3s: base and overlays
scripts/              smoke test, DB isolation check
docs/                 architecture, events, realtime, calendar, k3s, ADRs
```
