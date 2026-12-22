import uuid
from datetime import date, datetime
from typing import Annotated, Self

from pydantic import BeforeValidator, Field, StringConstraints, model_validator

from app.models import TaskPriority, TaskStatus, TaskVisibility
from famtasks_common.schemas import CamelModel


def _blank_to_none(value: object) -> object:
    if isinstance(value, str) and not value.strip():
        return None
    return value


Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Description = Annotated[
    Annotated[str, StringConstraints(strip_whitespace=True, max_length=10_000)] | None,
    BeforeValidator(_blank_to_none),
]


class LabelCreate(CamelModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]
    color: Annotated[str, Field(pattern=r"^#[0-9a-fA-F]{6}$")]


class LabelOut(CamelModel):
    id: uuid.UUID
    family_id: uuid.UUID
    name: str
    color: str


class TaskCreate(CamelModel):
    title: Title
    description: Description = None
    priority: TaskPriority = TaskPriority.MEDIUM
    due_at: datetime | None = None
    assignee_id: uuid.UUID | None = None
    visibility: TaskVisibility = TaskVisibility.FAMILY
    label_ids: list[uuid.UUID] = Field(default_factory=list)


class TaskUpdate(CamelModel):
    """Partial update: only the fields present in the body change; ``null`` clears a field."""

    title: Title | None = None
    description: Description = None
    status: TaskStatus | None = None
    priority: TaskPriority | None = None
    due_at: datetime | None = None
    visibility: TaskVisibility | None = None
    label_ids: list[uuid.UUID] | None = None
    version: int

    @model_validator(mode="after")
    def _required_fields_are_not_null(self) -> Self:
        for name in ("title", "status", "priority", "visibility", "label_ids"):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        return self


class StatusChange(CamelModel):
    status: TaskStatus


class AssignRequest(CamelModel):
    assignee_id: uuid.UUID | None


class TaskQuery(CamelModel):
    """``GET /api/tasks`` query string. Due dates are whole days (UTC), both ends included."""

    q: Annotated[str, Field(max_length=200)] = ""
    status: TaskStatus | None = None
    priority: TaskPriority | None = None
    assignee: uuid.UUID | None = None
    label: uuid.UUID | None = None
    due_from: date | None = None
    due_to: date | None = None
    sort: Annotated[str, Field(pattern=r"^(due_at|created_at|priority):(asc|desc)$")] = (
        "created_at:desc"
    )
    page: Annotated[int, Field(ge=1)] = 1
    limit: Annotated[int, Field(ge=1, le=100)] = 20


class TaskOut(CamelModel):
    id: uuid.UUID
    family_id: uuid.UUID
    title: str
    description: str | None
    status: TaskStatus
    priority: TaskPriority
    due_at: datetime | None
    assignee_id: uuid.UUID | None
    created_by: uuid.UUID
    visibility: TaskVisibility
    version: int
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime
    labels: list[LabelOut]


class TaskPage(CamelModel):
    items: list[TaskOut]
    total: int
    page: int
    limit: int
    total_pages: int
