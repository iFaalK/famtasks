"""Tasks and family labels. Label routes are declared first so ``/labels`` is not taken
for a task id."""

import math
import uuid
from typing import Annotated

from fastapi import APIRouter, Query, status

from app.api.deps import MemberDep
from app.db import SessionDep
from app.models import TaskStatus
from app.schemas.tasks import (
    AssignRequest,
    LabelCreate,
    LabelOut,
    StatusChange,
    TaskCreate,
    TaskOut,
    TaskPage,
    TaskQuery,
    TaskUpdate,
)
from app.services import labels as label_service
from app.services import tasks as task_service

router = APIRouter(prefix="/api/tasks", tags=["tasks"])


# ---------- labels ----------
@router.get("/labels")
async def list_labels(member: MemberDep, session: SessionDep) -> list[LabelOut]:
    labels = await label_service.list_labels(session, member)
    return [LabelOut.model_validate(label) for label in labels]


@router.post("/labels", status_code=status.HTTP_201_CREATED)
async def create_label(data: LabelCreate, member: MemberDep, session: SessionDep) -> LabelOut:
    return LabelOut.model_validate(await label_service.create_label(session, member, data))


@router.delete("/labels/{label_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_label(label_id: uuid.UUID, member: MemberDep, session: SessionDep) -> None:
    await label_service.delete_label(session, member, label_id)


# ---------- tasks ----------
@router.get("")
async def list_tasks(
    query: Annotated[TaskQuery, Query()], member: MemberDep, session: SessionDep
) -> TaskPage:
    """Search: ?q=&status=&priority=&assignee=&label=&dueFrom=&dueTo=&sort=&page=&limit=."""
    tasks, total = await task_service.search_tasks(session, member, query)
    return TaskPage(
        items=[TaskOut.model_validate(task) for task in tasks],
        total=total,
        page=query.page,
        limit=query.limit,
        total_pages=math.ceil(total / query.limit),
    )


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_task(data: TaskCreate, member: MemberDep, session: SessionDep) -> TaskOut:
    return TaskOut.model_validate(await task_service.create_task(session, member, data))


@router.get("/{task_id}")
async def get_task(task_id: uuid.UUID, member: MemberDep, session: SessionDep) -> TaskOut:
    return TaskOut.model_validate(await task_service.get_task(session, member, task_id))


@router.patch("/{task_id}")
async def update_task(
    task_id: uuid.UUID, data: TaskUpdate, member: MemberDep, session: SessionDep
) -> TaskOut:
    """Partial update with optimistic locking (``version`` in the body)."""
    return TaskOut.model_validate(await task_service.update_task(session, member, task_id, data))


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_task(task_id: uuid.UUID, member: MemberDep, session: SessionDep) -> None:
    await task_service.delete_task(session, member, task_id)


@router.patch("/{task_id}/status")
async def change_status(
    task_id: uuid.UUID, data: StatusChange, member: MemberDep, session: SessionDep
) -> TaskOut:
    task = await task_service.change_status(session, member, task_id, data.status)
    return TaskOut.model_validate(task)


@router.post("/{task_id}/assign")
async def assign_task(
    task_id: uuid.UUID, data: AssignRequest, member: MemberDep, session: SessionDep
) -> TaskOut:
    task = await task_service.assign_task(session, member, task_id, data.assignee_id)
    return TaskOut.model_validate(task)


@router.post("/{task_id}/complete")
async def complete_task(task_id: uuid.UUID, member: MemberDep, session: SessionDep) -> TaskOut:
    task = await task_service.change_status(session, member, task_id, TaskStatus.DONE)
    return TaskOut.model_validate(task)
