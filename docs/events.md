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

Payload fields are defined together with the business logic of each event (Sprint 2+).
A breaking payload change bumps `version`.

## Delivery guarantees

- **At least once.** A message is acked after its handler succeeds, so a crash means
  redelivery. Handlers must be idempotent (use `event_id`).
- **Retry.** A failing handler is retried in-process with backoff (3 attempts), then the message
  is rejected without requeue and lands in the DLQ.
- **Invalid messages** (not a valid envelope) go to the DLQ at once.
- **Unknown types** in a queue (e.g. from a `task.*` binding) are acked and skipped.
- Prometheus alerts on any message in a `*.dlq` queue.
