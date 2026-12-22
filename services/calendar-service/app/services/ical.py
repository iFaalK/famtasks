import hashlib
import secrets
from collections.abc import Iterable
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Event, IcalToken, Task
from app.services.events import task_visible_to
from famtasks_common.auth import Member
from famtasks_common.errors import NotFoundError

CLOSED_STATUSES = ("done", "abandoned")
UID_DOMAIN = "famtasks.app"


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def issue_token(session: AsyncSession, member: Member) -> str:
    """A new token for the user; the previous one stops working."""
    token = secrets.token_urlsafe(32)
    row = {"user_id": member.user_id, "family_id": member.family_id, "token_hash": _hash(token)}
    await session.execute(
        insert(IcalToken)
        .values(row)
        .on_conflict_do_update(
            index_elements=[IcalToken.user_id],
            set_={**row, "created_at": func.now()},
        )
    )
    await session.commit()
    return token


async def feed(session: AsyncSession, token: str) -> tuple[list[Event], list[Task]]:
    owner = await session.scalar(select(IcalToken).where(IcalToken.token_hash == _hash(token)))
    if owner is None:
        raise NotFoundError()
    member = Member(user_id=owner.user_id, family_id=owner.family_id, is_admin=False)
    events = await session.scalars(
        select(Event).where(Event.family_id == member.family_id).order_by(Event.starts_at)
    )
    deadlines = await session.scalars(
        select(Task)
        .where(
            task_visible_to(member),
            Task.due_at.is_not(None),
            Task.status.not_in(CLOSED_STATUSES),
        )
        .order_by(Task.due_at)
    )
    return list(events), list(deadlines)


def render(events: Iterable[Event], deadlines: Iterable[Task], tz: ZoneInfo, now: datetime) -> str:
    """An RFC 5545 VCALENDAR: CRLF line ends, escaped text, lines folded at 75 octets."""
    stamp = _utc(now)
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//FamTasks//Calendar//UK",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "X-WR-CALNAME:FamTasks",
    ]
    for event in events:
        lines += ["BEGIN:VEVENT", f"UID:event-{event.id}@{UID_DOMAIN}", f"DTSTAMP:{stamp}"]
        if event.all_day:
            start, end = _all_day_dates(event.starts_at, event.ends_at, tz)
            lines += [f"DTSTART;VALUE=DATE:{start:%Y%m%d}", f"DTEND;VALUE=DATE:{end:%Y%m%d}"]
        else:
            lines += [f"DTSTART:{_utc(event.starts_at)}", f"DTEND:{_utc(event.ends_at)}"]
        lines.append(f"SUMMARY:{_text(event.title)}")
        if event.description:
            lines.append(f"DESCRIPTION:{_text(event.description)}")
        lines += [f"LAST-MODIFIED:{_utc(event.updated_at)}", "END:VEVENT"]
    for task in deadlines:
        assert task.due_at is not None
        lines += [
            "BEGIN:VEVENT",
            f"UID:task-{task.id}@{UID_DOMAIN}",
            f"DTSTAMP:{stamp}",
            f"DTSTART:{_utc(task.due_at)}",
            f"SUMMARY:{_text('Дедлайн: ' + task.title)}",
            "END:VEVENT",
        ]
    lines.append("END:VCALENDAR")
    return "".join(_fold(line) + "\r\n" for line in lines)


def _utc(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")


def _all_day_dates(starts_at: datetime, ends_at: datetime, tz: ZoneInfo) -> tuple[date, date]:
    # DTEND of a date is exclusive. An end at local midnight (as the frontend sends a selected
    # day range) is already exclusive; any other end time still covers its own day.
    start = starts_at.astimezone(tz)
    end = ends_at.astimezone(tz)
    end_date = end.date() if end.time() == time() else end.date() + timedelta(days=1)
    return start.date(), max(end_date, start.date() + timedelta(days=1))


def _text(value: str) -> str:
    return (
        value.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
        .replace("\r", "\\n")
    )


def _fold(line: str) -> str:
    # 75 octets per line; a continuation starts with a space. Never split a UTF-8 character.
    parts: list[str] = []
    current, size, limit = "", 0, 75
    for char in line:
        width = len(char.encode())
        if size + width > limit:
            parts.append(current)
            current, size, limit = "", 0, 74
        current += char
        size += width
    parts.append(current)
    return "\r\n ".join(parts)


def feed_url(base_url: str, token: str) -> str:
    return f"{base_url.rstrip('/')}/api/calendar/ical/{token}.ics"
