"""Importing this package registers every model on ``Base.metadata`` (used by Alembic)."""

from app.models.collab import Activity, Comment, Task, User
from famtasks_common.db import Base

__all__ = ["Activity", "Base", "Comment", "Task", "User"]
