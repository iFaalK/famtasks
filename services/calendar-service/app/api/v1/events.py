import uuid

from fastapi import APIRouter, status

from app.db import SessionDep
from app.schemas.calendar import EventCreate, EventOut, EventUpdate
from app.services import events as event_service
from famtasks_common.auth import MemberDep

router = APIRouter(prefix="/api/calendar/events", tags=["events"])


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_event(data: EventCreate, member: MemberDep, session: SessionDep) -> EventOut:
    return EventOut.model_validate(await event_service.create_event(session, member, data))


@router.patch("/{event_id}")
async def update_event(
    event_id: uuid.UUID, data: EventUpdate, member: MemberDep, session: SessionDep
) -> EventOut:
    """Partial update: only the fields present in the body change."""
    event = await event_service.update_event(session, member, event_id, data)
    return EventOut.model_validate(event)


@router.delete("/{event_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_event(event_id: uuid.UUID, member: MemberDep, session: SessionDep) -> None:
    await event_service.delete_event(session, member, event_id)
