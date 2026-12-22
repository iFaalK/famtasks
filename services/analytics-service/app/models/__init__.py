"""Importing this package registers every model on ``Base.metadata`` (used by Alembic)."""

from app.models import task_stat  # noqa: F401
from famtasks_common.db import Base

__all__ = ["Base"]
