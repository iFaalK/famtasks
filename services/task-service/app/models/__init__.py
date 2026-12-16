"""Importing this package registers every model on ``Base.metadata`` (used by Alembic)."""

from app.models.base import Base
from app.models.task import Label, Task, TaskPriority, TaskStatus, TaskVisibility, task_labels

__all__ = ["Base", "Label", "Task", "TaskPriority", "TaskStatus", "TaskVisibility", "task_labels"]
