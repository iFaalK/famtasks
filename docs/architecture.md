# Architecture

FamTasks is a browser app where family members create, assign and track tasks together in real
time. Five Python services behind one NGINX gateway, a React SPA, PostgreSQL, RabbitMQ and
Prometheus + Grafana, all in Docker Compose; the app also runs on k3s ([k3s.md](k3s.md)).

## Services

| Service | API prefix | Schema | Publishes | Consumes |
|---|---|---|---|---|
| user-service | `/api/users` | `users` | `user.*`, `family.*` | — |
| task-service | `/api/tasks` | `tasks` | `task.*` | `family.member_joined`, `family.member_removed` |
| collab-service | `/api/collab`, `/ws` | `collab` | `comment.created` | `task.*`, `family.*`, `calendar.*` |
| calendar-service | `/api/calendar` | `calendar` | `calendar.*` | `task.*`, `family.member_joined`, `family.member_removed` |
| analytics-service | `/api/analytics` | `analytics` | — | `task.*`, `family.*` |

- **user-service:** registration, login, JWT and refresh token (httpOnly cookie), Google
  sign-in, the user's family (one per user), invitations and member roles (`admin`, `member`).
- **task-service:** tasks (status `todo`, `in_progress`, `done`, `abandoned`; priority; assignee;
  due date; labels; `family` or `private` visibility; optimistic locking by `version`), family
  labels, full-text search.
- **collab-service:** task comments, family activity feed, WebSocket channel with presence
  ([realtime.md](realtime.md)). Runs as a single replica: connections live in the process.
- **calendar-service:** family events plus task deadlines, iCal export by a secret token
  ([calendar.md](calendar.md)).
- **analytics-service:** summary, per-member productivity, trend and CSV report, built only from
  events.

The HTTP contract follows the frontend's `frontend/src/api/*.ts` (JSON in camelCase), plus the
items from the spec it lacks: the `abandoned` status, `PATCH /api/tasks/{id}/status` and the public
`/api/calendar/ical/{token}.ics`.

## Request path

```
browser ─► nginx :80 ─┬─ /api/users/*      ─► user-service :8000
                      ├─ /api/tasks*       ─► task-service
                      ├─ /api/collab/*, /ws ─► collab-service
                      ├─ /api/calendar/*   ─► calendar-service
                      ├─ /api/analytics/*  ─► analytics-service
                      └─ /*                ─► frontend :8080 (static SPA)
```

NGINX keeps the prefix, sets `X-Request-ID`, rate-limits `/api/users/auth/*` harder and answers
unknown `/api/*` routes, 429 and 502–504 in the common error format.

## Shared conventions (`libs/common`)

Every service starts from `create_app()` and gets:

- `/health` (process is up) and `/ready` (DB and RabbitMQ reachable), at the root and under the
  API prefix; `/metrics` for Prometheus; OpenAPI at `<prefix>/docs`.
- JSON logs on stdout with `request_id`.
- Errors as `{"error": {"code": "...", "message": "..."}}`.
- JWT auth through `get_current_user` (HS256; verification is behind an interface so RS256 can
  replace it). Public: `/health`, `/ready`, `/metrics`, `/api/users/auth/*`, the iCal feed.

Shared code for the services' own parts: the SQLAlchemy `Base` with the naming convention,
`CamelModel` for camelCase JSON, the Alembic environment (`run_migrations`) and
`EventPublisher.from_settings` / `EventConsumer.from_settings`.

## Data

One PostgreSQL database, one schema and one login role per service. A role owns only its schema,
has `search_path` pinned to it and cannot reach other schemas or `public`
(`scripts/check-db-isolation.sh` verifies this). Services never read each other's data; they keep
what they need from events. Migrations: Alembic per service, applied on container start
(`RUN_MIGRATIONS=false` turns it off).

## Observability

Prometheus scrapes the services, NGINX, PostgreSQL and RabbitMQ exporters; Grafana ships the
"Services overview" dashboard; alert rules cover targets down, 5xx rate, p95 latency, queue
backlog and DLQ messages.
