"""Importing this package registers every model on ``Base.metadata`` (used by Alembic)."""

from app.models.calendar import Event, FamilyMember, IcalToken, Task
from famtasks_common.db import Base

__all__ = ["Base", "Event", "FamilyMember", "IcalToken", "Task"]
