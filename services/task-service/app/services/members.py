import uuid

from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import FamilyMember
from app.services.tasks import unassign_member


async def add_member(session: AsyncSession, family_id: uuid.UUID, user_id: uuid.UUID) -> None:
    # Upsert: the event can be redelivered, and a removed user can join another family.
    statement = insert(FamilyMember).values(user_id=user_id, family_id=family_id)
    await session.execute(
        statement.on_conflict_do_update(
            index_elements=[FamilyMember.user_id], set_={"family_id": family_id}
        )
    )
    await session.commit()


async def remove_member(session: AsyncSession, family_id: uuid.UUID, user_id: uuid.UUID) -> None:
    # By family too: a late event must not drop the user from the family they joined since.
    await session.execute(
        delete(FamilyMember).where(
            FamilyMember.user_id == user_id, FamilyMember.family_id == family_id
        )
    )
    await unassign_member(session, family_id, user_id)  # commits the removal as well
