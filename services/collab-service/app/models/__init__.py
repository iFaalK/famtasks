"""Importing this package registers every model on ``Base.metadata`` (used by Alembic)."""

from app.models import comment  # noqa: F401
from app.models.base import Base

__all__ = ["Base"]
