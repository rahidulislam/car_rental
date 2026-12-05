"""Staff membership (roles per company) and the actor it builds."""

from datetime import UTC, datetime
from typing import Any

import pytest
from django.contrib.auth.models import AnonymousUser

from accounts.models import User
from renten.rental.staff.domain import (
    AlreadyMember,
    LastOwner,
    MemberStatus,
    NoChange,
    Role,
    permissions_for,
)
from renten.rental.staff.models import Membership
from renten.rental.staff.services import StaffService
from renten.shared.actors import ActorKind
from renten.shared.audit.models import AuditLog
from renten.shared.clock import FixedClock
from renten.shared.errors import NotFound
from renten.shared.permissions import PermissionDenied

pytestmark = pytest.mark.django_db

NOW = datetime(2026, 12, 5, 3, tzinfo=UTC)


def user(email: str) -> Any:
    account = User(email=email, username=email.split("@")[0], phone="01700000000")
    account.set_password("x-long-password")
    account.save()
    return account


@pytest.fixture
def service() -> StaffService:
    return StaffService(FixedClock(NOW))


@pytest.fixture
def owner(service: StaffService) -> Any:
    account = user("owner@example.com")
    service.grant_from_console(email=account.email, role=Role.OWNER)
    return service.actor_for(account)


def test_the_first_owner_is_granted_from_the_console(service: StaffService) -> None:
    account = user("boss@example.com")
    member = service.grant_from_console(email="BOSS@example.com ", role=Role.OWNER)

    assert member.role == Role.OWNER
    assert member.created_at == NOW
    entry = AuditLog.objects.get(action="staff.member_added")
    assert entry.actor_kind == ActorKind.SYSTEM
    assert entry.after == {"role": "owner"}
    assert "boss" not in str(entry.after) + entry.target_id  # no personal data
    assert service.actor_for(account) is not None


def test_actor_carries_the_roles_permissions_and_who_it_is(
    service: StaffService,
) -> None:
    account = user("m@example.com")
    member = service.grant_from_console(email=account.email, role=Role.MANAGER)

    actor = service.actor_for(account)

    assert actor is not None
    assert actor.role is Role.MANAGER
    assert actor.permissions == permissions_for(Role.MANAGER)
    assert actor.member_id == member.public_id
    assert (actor.ref.kind, actor.ref.id) == (ActorKind.USER, str(account.pk))


def test_no_actor_without_an_active_membership(service: StaffService) -> None:
    outsider = user("x@example.com")
    suspended = user("s@example.com")
    service.grant_from_console(email=suspended.email, role=Role.STAFF)
    Membership.objects.filter(user=suspended).update(status=MemberStatus.SUSPENDED)
    inactive = user("i@example.com")
    service.grant_from_console(email=inactive.email, role=Role.STAFF)
    inactive.is_active = False

    assert service.actor_for(outsider) is None
    assert service.actor_for(suspended) is None
    assert service.actor_for(inactive) is None
    assert service.actor_for(AnonymousUser()) is None


def test_django_superuser_flags_grant_nothing(service: StaffService) -> None:
    root = user("root@example.com")
    root.is_superuser = root.is_staff = True
    root.save()
    assert service.actor_for(root) is None


def test_owner_adds_a_member(service: StaffService, owner: Any) -> None:
    user("new@example.com")
    member = service.add_member(owner, email="new@example.com", role=Role.STAFF)
    assert member.role == Role.STAFF
    assert AuditLog.objects.filter(
        action="staff.member_added", actor_kind=ActorKind.USER
    ).exists()


def test_adding_needs_staff_manage(service: StaffService) -> None:
    account = user("m@example.com")
    service.grant_from_console(email=account.email, role=Role.MANAGER)
    manager = service.actor_for(account)
    assert manager is not None
    user("new@example.com")
    with pytest.raises(PermissionDenied):
        service.add_member(manager, email="new@example.com", role=Role.STAFF)


def test_adding_twice_or_an_unknown_email_is_refused(
    service: StaffService, owner: Any
) -> None:
    with pytest.raises(AlreadyMember):
        service.add_member(owner, email="owner@example.com", role=Role.STAFF)
    with pytest.raises(NotFound):
        service.add_member(owner, email="nobody@example.com", role=Role.STAFF)


def test_changing_a_role_changes_permissions_and_is_audited(
    service: StaffService, owner: Any
) -> None:
    account = user("s@example.com")
    member = service.add_member(owner, email=account.email, role=Role.STAFF)

    service.change_role(owner, member.public_id, Role.MANAGER)

    actor = service.actor_for(account)
    assert actor is not None and actor.role is Role.MANAGER
    entry = AuditLog.objects.get(action="staff.role_changed")
    assert (entry.before, entry.after) == ({"role": "staff"}, {"role": "manager"})
    with pytest.raises(NoChange):
        service.change_role(owner, member.public_id, Role.MANAGER)


def test_the_last_owner_cannot_demote_or_suspend_themselves(
    service: StaffService, owner: Any
) -> None:
    with pytest.raises(LastOwner):
        service.change_role(owner, owner.member_id, Role.MANAGER)
    with pytest.raises(LastOwner):
        service.set_status(owner, owner.member_id, MemberStatus.SUSPENDED)
    assert Membership.objects.get(public_id=owner.member_id).role == Role.OWNER


def test_a_second_owner_lets_the_first_step_down(
    service: StaffService, owner: Any
) -> None:
    user("two@example.com")
    service.add_member(owner, email="two@example.com", role=Role.OWNER)
    service.change_role(owner, owner.member_id, Role.MANAGER)
    assert Membership.objects.get(public_id=owner.member_id).role == Role.MANAGER


def test_suspending_and_reactivating(service: StaffService, owner: Any) -> None:
    account = user("s@example.com")
    member = service.add_member(owner, email=account.email, role=Role.STAFF)

    service.set_status(owner, member.public_id, MemberStatus.SUSPENDED)
    assert service.actor_for(account) is None
    with pytest.raises(NoChange):
        service.set_status(owner, member.public_id, MemberStatus.SUSPENDED)

    service.set_status(owner, member.public_id, MemberStatus.ACTIVE)
    assert service.actor_for(account) is not None


def test_members_lists_the_team_for_owners_only(
    service: StaffService, owner: Any
) -> None:
    user("s@example.com")
    service.add_member(owner, email="s@example.com", role=Role.STAFF)
    rows = service.members(owner)
    assert [(r.email, r.role) for r in rows] == [
        ("owner@example.com", Role.OWNER),
        ("s@example.com", Role.STAFF),
    ]
    staff = service.actor_for(User.objects.get(email="s@example.com"))
    assert staff is not None
    with pytest.raises(PermissionDenied):
        service.members(staff)


def test_unknown_member_is_not_found(service: StaffService, owner: Any) -> None:
    from uuid import uuid4

    with pytest.raises(NotFound):
        service.change_role(owner, uuid4(), Role.STAFF)


def test_the_database_refuses_an_unknown_role() -> None:
    from django.db import IntegrityError

    account = user("z@example.com")
    with pytest.raises(IntegrityError):
        Membership.objects.create(user=account, role="admin", created_at=NOW)
