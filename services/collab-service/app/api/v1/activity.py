from typing import Annotated

from fastapi import APIRouter, Query

from app.db import SessionDep
from app.schemas.collab import ActivityOut, ActivityQuery
from app.services import activity as activity_service
from famtasks_common.auth import MemberDep
from famtasks_common.schemas import Page

router = APIRouter(prefix="/api/collab/activity", tags=["activity"])


@router.get("")
async def list_activity(
    query: Annotated[ActivityQuery, Query()], member: MemberDep, session: SessionDep
) -> Page[ActivityOut]:
    """Family activity feed, newest first: ?page=&limit=."""
    entries, total = await activity_service.list_activity(session, member, query.page, query.limit)
    items = [ActivityOut.model_validate(entry) for entry in entries]
    return Page.of(items, total, query.page, query.limit)
