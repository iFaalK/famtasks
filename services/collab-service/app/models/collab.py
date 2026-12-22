import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Index, String, Text, Uuid, func
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from famtasks_common.db import Base


class User(Base):
    # Names for comments and the activity feed, from family.member_joined.
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    display_name: Mapped[str] = mapped_column(String(100))


class Task(Base):
    # What collab needs of a task, from task.* events: who may see it and its title.
    __tablename__ = "tasks"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    family_id: Mapped[uuid.UUID] = mapped_column(index=True)
    title: Mapped[str] = mapped_column(String(200))
    visibility: Mapped[str] = mapped_column(String(8))
    created_by: Mapped[uuid.UUID]
    assignee_id: Mapped[uuid.UUID | None]
    # Events can arrive out of order: an older version is ignored.
    version: Mapped[int]


class Comment(Base):
    __tablename__ = "comments"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    task_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tasks.id", ondelete="CASCADE"), index=True
    )
    family_id: Mapped[uuid.UUID]
    author_id: Mapped[uuid.UUID]
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Activity(Base):
    __tablename__ = "activity"
    __table_args__ = (Index("ix_activity_family_id_occurred_at", "family_id", "occurred_at"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # Unique, so a redelivered event does not add a second entry.
    event_id: Mapped[uuid.UUID] = mapped_column(unique=True)
    family_id: Mapped[uuid.UUID]
    actor_id: Mapped[uuid.UUID]
    actor_name: Mapped[str | None] = mapped_column(String(100))
    # Shown by the frontend as is, so it is Ukrainian text.
    action: Mapped[str] = mapped_column(String(100))
    # No foreign key: the entry outlives the task.
    task_id: Mapped[uuid.UUID | None]
    task_title: Mapped[str | None] = mapped_column(String(200))
    details: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    # NULL: the whole family sees it; otherwise only these users (a private task).
    private_to: Mapped[list[uuid.UUID] | None] = mapped_column(ARRAY(Uuid()))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
