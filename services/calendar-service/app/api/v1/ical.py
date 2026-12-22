from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Response

from app.config import get_settings
from app.db import SessionDep
from app.schemas.calendar import IcalTokenOut
from app.services import ical
from famtasks_common.auth import MemberDep

router = APIRouter(prefix="/api/calendar", tags=["ical"])


@router.post("/ical-token")
async def issue_ical_token(member: MemberDep, session: SessionDep) -> IcalTokenOut:
    """A personal feed link; issuing a new one revokes the old."""
    token = await ical.issue_token(session, member)
    return IcalTokenOut(token=token, ical_url=ical.feed_url(get_settings().public_base_url, token))


@router.get("/ical/{token}.ics")
async def ical_feed(token: str, session: SessionDep) -> Response:
    # Public: calendar apps send no JWT, the token in the path is the access.
    events, deadlines = await ical.feed(session, token)
    body = ical.render(events, deadlines, ZoneInfo(get_settings().ical_timezone), datetime.now(UTC))
    return Response(
        body,
        media_type="text/calendar; charset=utf-8",
        headers={"Cache-Control": "private, max-age=300"},
    )
