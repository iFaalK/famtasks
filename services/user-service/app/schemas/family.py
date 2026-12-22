import uuid
from datetime import datetime
from typing import Annotated

from pydantic import StringConstraints

from app.models import Family, Role
from famtasks_common.schemas import CamelModel

FamilyName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class CreateFamilyRequest(CamelModel):
    name: FamilyName


class ChangeRoleRequest(CamelModel):
    role: Role


class FamilyMemberOut(CamelModel):
    user_id: uuid.UUID
    display_name: str
    email: str
    role: Role
    joined_at: datetime


class FamilyOut(CamelModel):
    id: uuid.UUID
    name: str
    created_by: uuid.UUID
    created_at: datetime
    members: list[FamilyMemberOut]

    @classmethod
    def from_family(cls, family: Family) -> "FamilyOut":
        return cls(
            id=family.id,
            name=family.name,
            created_by=family.created_by,
            created_at=family.created_at,
            members=[
                FamilyMemberOut(
                    user_id=m.user_id,
                    display_name=m.user.display_name,
                    email=m.user.email,
                    role=Role(m.role),
                    joined_at=m.joined_at,
                )
                for m in family.members
            ],
        )


class FamilyWithToken(CamelModel):
    """The access token carries ``familyId`` and ``role``, so joining a family reissues it."""

    family: FamilyOut
    access_token: str


class InvitationOut(CamelModel):
    token: str
    invite_url: str
    expires_at: datetime
