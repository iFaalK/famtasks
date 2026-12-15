import uuid

from fastapi import APIRouter, Depends

from famtasks_common import NotImplementedYetError, get_current_user

router = APIRouter(
    prefix="/api/calendar/events", tags=["events"], dependencies=[Depends(get_current_user)]
)


@router.post("")
async def create_event() -> None:
    raise NotImplementedYetError()


@router.patch("/{event_id}")
async def update_event(event_id: uuid.UUID) -> None:
    raise NotImplementedYetError()


@router.delete("/{event_id}")
async def delete_event(event_id: uuid.UUID) -> None:
    raise NotImplementedYetError()
