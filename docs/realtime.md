# Realtime (`/ws`)

collab-service keeps one WebSocket per open browser tab and pushes family changes to it, so
the frontend reloads only what changed.

## Connection

`wss://<host>/ws?token=<access token>`. The token goes in the query string because browsers
cannot set headers on a WebSocket; nginx logs `$uri` without the query, so it does not reach
the logs. A missing or invalid token, or a user without a family, closes the socket with code
1008.

The token is checked once, on connect. When a member is removed from the family
(`family.member_removed`), collab-service closes their connections with 1008 and refuses tokens
issued before the removal: they still carry the family until they expire. This list lives in the
process, like the connections, so a restart forgets it; the tokens it guards expire within
`JWT_TTL_SECONDS` anyway.

## Messages

Every message is JSON `{"type": "...", "data": ...}`, field names in camelCase.

| `type` | `data` | Sent to |
|---|---|---|
| `ping` | `null` | the connection, every 25 s; answer `{"type": "pong"}` before the next ping or the server closes it |
| `presence` | ids of the family members online | the family, on every connect and disconnect |
| `task.created`, `task.updated`, `task.status_changed`, `task.deleted` | the event payload ([events.md](events.md)) | the family; a private task only to its creator and assignee |
| `family.member_joined`, `family.member_removed`, `family.member_role_changed` | the event payload | the family |
| `calendar.event_created`, `calendar.event_updated`, `calendar.event_deleted` | the event payload | the family |
| `comment.added`, `comment.updated` | the comment, as `GET /api/collab/comments` returns it | everyone who sees the task |
| `comment.deleted` | `{"id", "taskId"}` | everyone who sees the task |

## Limits

- Connections live in the collab-service process, so it runs as one replica. A second replica
  would consume only part of the events from the shared queue and miss sends to clients
  connected elsewhere.
- A message is sent once and nothing is replayed after a reconnect: changes made while a client
  was offline show up the next time it loads that data.
