import uuid

import pytest

from famtasks_common.auth import CurrentUser, Member, member_from_user
from famtasks_common.errors import ForbiddenError


def test_member_from_token_claims() -> None:
    user_id, family_id = uuid.uuid4(), uuid.uuid4()
    user = CurrentUser(id=user_id, claims={"familyId": str(family_id), "role": "admin"})
    assert member_from_user(user) == Member(user_id=user_id, family_id=family_id, is_admin=True)


def test_user_without_family_is_forbidden() -> None:
    user = CurrentUser(id=uuid.uuid4(), claims={"familyId": None, "role": None})
    with pytest.raises(ForbiddenError):
        member_from_user(user)
