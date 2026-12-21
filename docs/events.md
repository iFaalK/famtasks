# Events

Services talk to each other only through RabbitMQ events; no service calls another over HTTP.

## Topology

Defined in [`infra/rabbitmq/definitions.json`](../infra/rabbitmq/definitions.json) and loaded by
the one-shot `rabbitmq-init` container. Code only looks it up, it never declares it.

- Exchange `famtasks.events` (topic). Routing key = event `type`.
- One queue per consuming service: `<service>.events`.
- Dead letters: `<service>.events` → exchange `famtasks.events.dlx` (direct) → `<service>.events.dlq`.

## Envelope

```json
{
  "event_id": "uuid",
  "type": "task.created",
  "version": 1,
  "occurred_at": "2026-12-15T10:00:00Z",
  "producer": "task-service",
  "family_id": "uuid or null",
  "payload": {}
}
```

`EventEnvelope` in [`famtasks_common/events.py`](../libs/common/src/famtasks_common/events.py).
The AMQP message also carries `message_id = event_id`, `type`, `app_id = producer` and the
`x-request-id` header, so logs of one request can be followed across services.

## Event catalogue

| Type | Producer | Consumers |
|---|---|---|
| `user.registered` | user-service | — |
| `family.created` | user-service | collab, analytics |
| `family.member_joined` | user-service | collab, analytics |
| `family.member_removed` | user-service | task, collab, analytics |
| `family.member_role_changed` | user-service | collab, analytics |
| `task.created` | task-service | collab, calendar, analytics |
| `task.updated` | task-service | collab, calendar, analytics |
| `task.status_changed` | task-service | collab, analytics |
| `task.deleted` | task-service | collab, calendar, analytics |
| `comment.created` | collab-service | — |

A breaking payload change bumps `version`.

## Payloads

Field names are snake_case, like the envelope. Ids are UUID strings. `family_id` is in the
envelope, not repeated in the payload.

### user-service

| Type | `family_id` | Payload |
|---|---|---|
| `user.registered` | `null` | `user_id`, `display_name` |
| `family.created` | the family | `name`, `created_by` |
| `family.member_joined` | the family | `user_id`, `display_name`, `role` (`admin` \| `member`) |
| `family.member_role_changed` | the family | `user_id`, `role` |
| `family.member_removed` | the family | `user_id` |

Creating a family publishes `family.created` and then `family.member_joined` for the creator
(role `admin`), so the member list can be built from `family.member_joined` alone.

## Delivery guarantees

- **Published after commit.** An event goes out only once the change is in the database. If
  the broker is unavailable at that moment the event is logged as not published and lost; the
  request still succeeds (there is no outbox).
- **At least once.** A message is acked after its handler succeeds, so a crash means
  redelivery. Handlers must be idempotent (use `event_id`).
- **Retry.** A failing handler is retried in-process with backoff (3 attempts), then the message
  is rejected without requeue and lands in the DLQ.
- **Invalid messages** (not a valid envelope) go to the DLQ at once.
- **Unknown types** in a queue (e.g. from a `task.*` binding) are acked and skipped.
- Prometheus alerts on any message in a `*.dlq` queue.
