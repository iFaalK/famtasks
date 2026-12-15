"""Tasks and family labels. Label routes are declared first so ``/labels`` is not taken
for a task id."""

import uuid

from fastapi import APIRouter, Depends

from famtasks_common import NotImplementedYetError, get_current_user

router = APIRouter(prefix="/api/tasks", tags=["tasks"], dependencies=[Depends(get_current_user)])


# ---------- labels ----------
@router.get("/labels")
async def list_labels() -> None:
    raise NotImplementedYetError()


@router.post("/labels")
async def create_label() -> None:
    raise NotImplementedYetError()


@router.delete("/labels/{label_id}")
async def delete_label(label_id: uuid.UUID) -> None:
    raise NotImplementedYetError()


# ---------- tasks ----------
@router.get("")
async def list_tasks() -> None:
    """Search: ?q=&status=&priority=&assignee=&label=&dueFrom=&dueTo=&sort=&page=."""
    raise NotImplementedYetError()


@router.post("")
async def create_task() -> None:
    raise NotImplementedYetError()


@router.get("/{task_id}")
async def get_task(task_id: uuid.UUID) -> None:
    raise NotImplementedYetError()


@router.patch("/{task_id}")
async def update_task(task_id: uuid.UUID) -> None:
    """Partial update with optimistic locking (``version`` in the body)."""
    raise NotImplementedYetError()


@router.delete("/{task_id}")
async def delete_task(task_id: uuid.UUID) -> None:
    raise NotImplementedYetError()


@router.patch("/{task_id}/status")
async def change_status(task_id: uuid.UUID) -> None:
    raise NotImplementedYetError()


@router.post("/{task_id}/assign")
async def assign_task(task_id: uuid.UUID) -> None:
    raise NotImplementedYetError()


@router.post("/{task_id}/complete")
async def complete_task(task_id: uuid.UUID) -> None:
    raise NotImplementedYetError()
