"""Family labels: any member can create and delete them."""

import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Label
from app.schemas.tasks import LabelCreate
from famtasks_common.auth import Member
from famtasks_common.errors import ConflictError, NotFoundError


async def list_labels(session: AsyncSession, member: Member) -> list[Label]:
    result = await session.scalars(
        select(Label).where(Label.family_id == member.family_id).order_by(Label.name)
    )
    return list(result)


async def create_label(session: AsyncSession, member: Member, data: LabelCreate) -> Label:
    label = Label(family_id=member.family_id, name=data.name, color=data.color)
    session.add(label)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise ConflictError("A label with this name already exists") from exc
    return label


async def delete_label(session: AsyncSession, member: Member, label_id: uuid.UUID) -> None:
    label = await session.get(Label, label_id)
    if label is None or label.family_id != member.family_id:
        raise NotFoundError("Label not found")
    await session.delete(label)
    await session.commit()
