import uuid
from datetime import datetime
from typing import Annotated, Any

from pydantic import Field, StringConstraints

from famtasks_common.schemas import CamelModel

Body = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class CommentCreate(CamelModel):
    task_id: uuid.UUID
    body: Body


class CommentUpdate(CamelModel):
    body: Body


class CommentOut(CamelModel):
    id: uuid.UUID
    task_id: uuid.UUID
    family_id: uuid.UUID
    author_id: uuid.UUID
    author_name: str | None = None
    body: str
    created_at: datetime
    edited_at: datetime | None


class ActivityQuery(CamelModel):
    page: Annotated[int, Field(ge=1)] = 1
    limit: Annotated[int, Field(ge=1, le=100)] = 20


class ActivityOut(CamelModel):
    id: uuid.UUID
    family_id: uuid.UUID
    actor_id: uuid.UUID
    actor_name: str | None
    action: str
    task_id: uuid.UUID | None
    task_title: str | None
    details: dict[str, Any] | None
    occurred_at: datetime
