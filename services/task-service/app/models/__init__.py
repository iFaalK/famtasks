"""Importing this package registers every model on ``Base.metadata`` (used by Alembic)."""

from app.models.member import FamilyMember
from app.models.task import Label, Task, TaskPriority, TaskStatus, TaskVisibility, task_labels
from famtasks_common.db import Base

__all__ = [
    "Base",
    "FamilyMember",
    "Label",
    "Task",
    "TaskPriority",
    "TaskStatus",
    "TaskVisibility",
    "task_labels",
]
