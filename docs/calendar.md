# Calendar (`/api/calendar`)

calendar-service keeps the family's events and shows task deadlines next to them. Deadlines come
from its copy of the tasks, built from `task.*` events ([events.md](events.md)); the calendar
never calls task-service.

## API

All endpoints except the feed need a JWT with a family (no token: 401, no family: 403).

| Method and path | Does |
|---|---|
| `GET /api/calendar?from=&to=` | `{events, deadlines}` for the period (ISO 8601, `to` after `from`) |
| `POST /api/calendar/events` | creates an event, 201 |
| `PATCH /api/calendar/events/{id}` | changes the fields present in the body |
| `DELETE /api/calendar/events/{id}` | deletes an event, 204 |
| `POST /api/calendar/ical-token` | issues the user's feed link `{token, icalUrl}` |
| `GET /api/calendar/ical/{token}.ics` | the iCal feed, public: the token is the access |

### Rules

- An event is in the period if it overlaps it, so one that started earlier still shows.
- Deadlines are the tasks with `dueAt` in the period that the user can see: `family` tasks and
  private ones they created or are assigned to.
- `endsAt` may not be before `startsAt`. A linked `taskId` must be a task the user can see, and
  `participantIds` must be members of the family. Otherwise 422.
- Any member creates events. Only the author or an admin changes or deletes one (403); an event
  of another family is 404.
- An all-day event is sent as local midnight in UTC; a range of whole days ends at the next
  local midnight.
- Each change publishes `calendar.event_created`, `calendar.event_updated` or
  `calendar.event_deleted`; collab-service relays them to the family over the WebSocket, and the
  open calendar reloads.

## iCal feed

The link goes into Google Calendar, Apple Calendar or Outlook as a subscription, which then
fetches it on its own schedule without signing in.

- One token per user. Only its SHA-256 is stored; issuing a new link revokes the old one, and a
  member removed from the family loses theirs. An unknown token is 404.
- The feed holds all family events and the user's open deadlines (not `done` or `abandoned`),
  shown as an event at the due time titled "Дедлайн: …".
- Times are in UTC. All-day events become dates in `ICAL_TIMEZONE` (default `Europe/Kyiv`):
  the feed has no time zone of the user.
- The response may be cached for 5 minutes, and calendar apps poll on their own schedule
  (Google Calendar can take up to a day), so changes reach them with a delay.
- The token is in the path, so nginx and the service's access log replace it with `***`.

## Settings

| Variable | Default | Used for |
|---|---|---|
| `PUBLIC_BASE_URL` | `http://localhost` | the host in `icalUrl` |
| `ICAL_TIMEZONE` | `Europe/Kyiv` | dates of all-day events in the feed |
