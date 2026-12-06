import pytest

from renten.rental.accounts.domain import (
    LastOwner,
    MemberStatus,
    Role,
    check_keeps_an_owner,
    permissions_for,
)
from renten.shared.permissions import (
    BOOKINGS_REFUND,
    PERMISSIONS,
    STAFF_MANAGE,
)

ACTIVE, SUSPENDED = MemberStatus.ACTIVE, MemberStatus.SUSPENDED


def test_every_role_has_a_permission_set() -> None:
    assert permissions_for(Role.OWNER) == PERMISSIONS
    assert BOOKINGS_REFUND in permissions_for(Role.MANAGER)
    assert STAFF_MANAGE not in permissions_for(Role.MANAGER)
    assert all(permissions_for(role) <= PERMISSIONS for role in Role)


@pytest.mark.parametrize(
    ("new_role", "new_status"),
    [(Role.MANAGER, ACTIVE), (Role.OWNER, SUSPENDED)],
    ids=["demote", "suspend"],
)
def test_the_last_active_owner_cannot_be_demoted_or_suspended(
    new_role: Role, new_status: MemberStatus
) -> None:
    with pytest.raises(LastOwner):
        check_keeps_an_owner(
            active_owners=1,
            member_role=Role.OWNER,
            member_status=ACTIVE,
            new_role=new_role,
            new_status=new_status,
        )


def test_an_owner_can_step_down_when_another_owner_remains() -> None:
    check_keeps_an_owner(
        active_owners=2,
        member_role=Role.OWNER,
        member_status=ACTIVE,
        new_role=Role.MANAGER,
        new_status=ACTIVE,
    )


def test_changes_to_other_members_never_need_an_owner_check() -> None:
    check_keeps_an_owner(
        active_owners=0,
        member_role=Role.STAFF,
        member_status=ACTIVE,
        new_role=Role.MANAGER,
        new_status=ACTIVE,
    )
