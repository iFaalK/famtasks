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
| `family.member_joined` | user-service | task, collab, calendar, analytics |
| `family.member_removed` | user-service | task, collab, calendar, analytics |
| `family.member_role_changed` | user-service | collab, analytics |
| `task.created` | task-service | collab, calendar, analytics |
| `task.updated` | task-service | collab, calendar, analytics |
| `task.status_changed` | task-service | collab, calendar, analytics |
| `task.deleted` | task-service | collab, calendar, analytics |
| `comment.created` | collab-service | — |
| `calendar.event_created` | calendar-service | collab |
| `calendar.event_updated` | calendar-service | collab |
| `calendar.event_deleted` | calendar-service | collab |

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

### task-service

Every `task.*` payload carries the task as it is after the change, plus who made it:

`task_id`, `title`, `status`, `priority`, `assignee_id`, `due_at`, `visibility`, `created_by`,
`completed_at`, `version`, `actor_id`.

| Type | Published when | Extra fields |
|---|---|---|
| `task.created` | a task is created | — |
| `task.updated` | any field except status changes (labels and assignee included) | `changes`: names of the changed fields |
| `task.status_changed` | the status changes | `previous_status` |
| `task.deleted` | a task is deleted | — |

A `PATCH` that changes the status and other fields publishes `task.updated`, then
`task.status_changed`. A change that leaves everything as it was publishes nothing.
`version` grows with every change: a consumer can ignore an event older than what it stored.
Consumers that show tasks to people must respect `visibility`: a `private` task belongs to
`created_by` and `assignee_id` only.

`actor_id` is `null` when task-service changes a task on its own: on `family.member_removed`
the removed user's tasks lose their assignee, one `task.updated` with `changes: ["assignee_id"]`
per task.

### What task-service consumes

task-service keeps its own list of family members (`family_members`) from
`family.member_joined` and `family.member_removed`, and accepts only a member of the family as
a task's assignee (otherwise 422).

### collab-service

| Type | `family_id` | Payload |
|---|---|---|
| `comment.created` | the family | `comment_id`, `task_id`, `author_id` |

### What collab-service consumes

- `family.member_joined`: the user's name, for comments and the activity feed.
- `task.*`: a copy of each task (`title`, `visibility`, `created_by`, `assignee_id`, `version`;
  an older `version` is ignored). `task.deleted` removes it with its comments.
- `task.*` and `family.member_*` add an entry to the family activity feed (the event id makes
  a redelivery harmless). Changes with `actor_id: null` update the copy but are not shown.
- Each event is then sent to the family over the WebSocket (see [realtime.md](realtime.md)).
- `calendar.*` is only relayed to the WebSocket; collab keeps no copy.

### calendar-service

`calendar.event_created`, `calendar.event_updated` and `calendar.event_deleted` share one
payload: the event after the change (before the deletion for `event_deleted`) and who made it.

| Field | Meaning |
|---|---|
| `event_id`, `title` | the event |
| `starts_at`, `ends_at`, `all_day` | when; an all-day event runs from local midnight, in UTC |
| `created_by` | its author |
| `task_id` | the linked task, or `null` |
| `participant_ids` | family members taking part |
| `actor_id` | who created, changed or deleted it |

### What calendar-service consumes

- `task.*`: a copy of each task for the deadlines in the calendar (`due_at`, `status`,
  `visibility`, `version`; an older `version` is ignored).
- `family.member_joined` and `family.member_removed`: who may be a participant. A removed
  member also leaves every event and loses their iCal token.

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
