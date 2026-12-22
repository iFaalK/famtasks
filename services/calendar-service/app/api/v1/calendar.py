from typing import Annotated

from fastapi import APIRouter, Query

from app.db import SessionDep
from app.schemas.calendar import CalendarOut, DeadlineOut, EventOut, RangeQuery
from app.services import events as event_service
from famtasks_common.auth import MemberDep

router = APIRouter(prefix="/api/calendar", tags=["calendar"])


@router.get("")
async def get_range(
    query: Annotated[RangeQuery, Query()], member: MemberDep, session: SessionDep
) -> CalendarOut:
    """Family events and task deadlines in ?from=&to= (ISO 8601)."""
    events, deadlines = await event_service.get_range(session, member, query.from_, query.to)
    return CalendarOut(
        events=[EventOut.model_validate(event) for event in events],
        deadlines=[DeadlineOut.model_validate(task) for task in deadlines],
    )
