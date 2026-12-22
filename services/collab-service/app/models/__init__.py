"""Importing this package registers every model on ``Base.metadata`` (used by Alembic)."""

from famtasks_common.db import Base

__all__ = ["Base"]
