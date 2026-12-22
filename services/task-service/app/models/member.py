import uuid

from sqlalchemy.orm import Mapped, mapped_column

from famtasks_common.db import Base


class FamilyMember(Base):
    # Copy of user-service memberships, kept up to date by family.member_* events.
    __tablename__ = "family_members"

    # One family per user, as in user-service.
    user_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    family_id: Mapped[uuid.UUID] = mapped_column(index=True)
