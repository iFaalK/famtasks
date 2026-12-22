import uuid
from datetime import datetime
from typing import Annotated, Self

from pydantic import BeforeValidator, Field, StringConstraints, model_validator

from famtasks_common.schemas import CamelModel

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


def _blank_to_none(value: object) -> object:
    return value.strip() or None if isinstance(value, str) else value


Description = Annotated[
    Annotated[str, StringConstraints(max_length=5000)] | None, BeforeValidator(_blank_to_none)
]


class EventCreate(CamelModel):
    title: Title
    description: Description = None
    starts_at: datetime
    ends_at: datetime
    all_day: bool = False
    task_id: uuid.UUID | None = None
    participant_ids: list[uuid.UUID] = Field(default_factory=list)

    @model_validator(mode="after")
    def _ends_after_start(self) -> Self:
        if self.ends_at < self.starts_at:
            raise ValueError("endsAt is before startsAt")
        return self


class EventUpdate(CamelModel):
    """Partial update: only the fields present in the body change."""

    title: Title | None = None
    description: Description = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    all_day: bool | None = None
    task_id: uuid.UUID | None = None
    participant_ids: list[uuid.UUID] | None = None


class EventOut(CamelModel):
    id: uuid.UUID
    family_id: uuid.UUID
    title: str
    description: str | None
    starts_at: datetime
    ends_at: datetime
    all_day: bool
    created_by: uuid.UUID
    task_id: uuid.UUID | None
    participant_ids: list[uuid.UUID]


class DeadlineOut(CamelModel):
    task_id: uuid.UUID = Field(validation_alias="id")
    title: str
    due_at: datetime
    assignee_id: uuid.UUID | None
    status: str


class CalendarOut(CamelModel):
    events: list[EventOut]
    deadlines: list[DeadlineOut]


class IcalTokenOut(CamelModel):
    token: str
    ical_url: str


class RangeQuery(CamelModel):
    from_: datetime = Field(alias="from")
    to: datetime

    @model_validator(mode="after")
    def _to_after_from(self) -> Self:
        if self.to <= self.from_:
            raise ValueError("to must be after from")
        return self
