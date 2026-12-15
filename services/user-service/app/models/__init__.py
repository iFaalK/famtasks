"""Importing this package registers every model on ``Base.metadata`` (used by Alembic)."""

from app.models import family, user  # noqa: F401
from app.models.base import Base

__all__ = ["Base"]
