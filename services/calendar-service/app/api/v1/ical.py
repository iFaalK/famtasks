"""iCal export: an authenticated user issues a feed token, calendar apps fetch the public
``/ical/{token}.ics`` without a JWT."""

from fastapi import APIRouter, Depends, Response

from famtasks_common import NotImplementedYetError, get_current_user

router = APIRouter(prefix="/api/calendar", tags=["ical"])

EMPTY_CALENDAR = "\r\n".join(
    [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//FamTasks//Calendar//UK",
        "CALSCALE:GREGORIAN",
        "END:VCALENDAR",
        "",
    ]
)


@router.post("/ical-token", dependencies=[Depends(get_current_user)])
async def issue_ical_token() -> None:
    raise NotImplementedYetError()


@router.get("/ical/{token}.ics")
async def ical_feed(token: str) -> Response:
    # Sprint 1: the token is not checked yet and the feed is always empty.
    return Response(EMPTY_CALENDAR, media_type="text/calendar")
