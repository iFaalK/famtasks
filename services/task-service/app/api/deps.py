import uuid
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends

from famtasks_common import CurrentUser, get_current_user
from famtasks_common.errors import ForbiddenError


@dataclass(frozen=True, slots=True)
class Member:
    """The caller as a family member, taken from the ``familyId`` and ``role`` token claims."""

    user_id: uuid.UUID
    family_id: uuid.UUID
    is_admin: bool


async def get_member(current: Annotated[CurrentUser, Depends(get_current_user)]) -> Member:
    family_id = current.claims.get("familyId")
    if not family_id:
        raise ForbiddenError("Join a family first")
    return Member(
        user_id=current.id,
        family_id=uuid.UUID(family_id),
        is_admin=current.claims.get("role") == "admin",
    )


MemberDep = Annotated[Member, Depends(get_member)]
