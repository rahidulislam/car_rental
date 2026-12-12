"""Staff membership use cases: who may use ``/manage/`` and with what role.

Django authenticates (login, password, session); this context decides what
the signed-in user may do, as an ``Actor`` for every other service. Audit
entries carry IDs and roles only, never names, phones or emails.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from django.db import IntegrityError, transaction

from renten.rental.accounts.domain import (
    AlreadyMember,
    MemberStatus,
    NoChange,
    Role,
    check_keeps_an_owner,
    permissions_for,
)
from renten.rental.accounts.models import Membership
from renten.rental.accounts.selectors import find_user
from renten.shared.actors import ActorKind, ActorRef
from renten.shared.audit.services import record_audit
from renten.shared.clock import Clock
from renten.shared.errors import NotFound
from renten.shared.permissions import (
    ONLINE_GUEST_PERMISSIONS,
    STAFF_MANAGE,
    Actor,
    authorize,
)


@dataclass(frozen=True, slots=True)
class StaffActor:
    """A signed-in staff member as other services see them."""

    permissions: frozenset[str]
    ref: ActorRef
    role: Role
    member_id: UUID

    def can(self, permission: str) -> bool:
        return permission in self.permissions


@dataclass(frozen=True, slots=True)
class GuestActor:
    """A visitor booking on the public site without an account."""

    permissions: frozenset[str] = ONLINE_GUEST_PERMISSIONS
    ref: ActorRef = ActorRef.system("online_guest")


def online_guest() -> GuestActor:
    """The actor for guest checkout (owner decision 2026-12-12): it may hold a
    car and pay for that hold, nothing else."""
    return GuestActor()


@dataclass(frozen=True, slots=True)
class MemberRow:
    public_id: UUID
    phone: str
    email: str
    name: str
    role: Role
    status: MemberStatus


def _label(user: Any) -> str:
    return (user.get_full_name() if hasattr(user, "get_full_name") else "") or str(user)


def _row(member: Membership) -> MemberRow:
    return MemberRow(
        public_id=member.public_id,
        phone=member.user.phone,
        email=member.user.email,
        name=_label(member.user),
        role=Role(member.role),
        status=MemberStatus(member.status),
    )


class StaffService:
    def __init__(self, clock: Clock) -> None:
        self.clock = clock

    # --- for the interface layer ------------------------------------------

    def actor_for(self, user: Any) -> StaffActor | None:
        """The actor for a signed-in user, or ``None`` if they are not an
        active member. No actor needed: this is how an actor is made."""
        if not (user.is_authenticated and user.is_active):
            return None
        member = Membership.objects.filter(
            user_id=user.pk, status=MemberStatus.ACTIVE
        ).first()
        if member is None:
            return None
        role = Role(member.role)
        return StaffActor(
            permissions=permissions_for(role),
            ref=ActorRef(ActorKind.USER, str(user.pk), _label(user)),
            role=role,
            member_id=member.public_id,
        )

    # --- managing the team (owner only: staff.manage) ----------------------

    def members(self, actor: Actor) -> list[MemberRow]:
        authorize(actor, STAFF_MANAGE)
        return [
            _row(m)
            for m in Membership.objects.select_related("user").order_by(
                "role", "user__phone"
            )
        ]

    @transaction.atomic
    def add_member(self, actor: Actor, *, login: str, role: Role) -> Membership:
        """Give an existing user account, found by email or phone, a role at
        this company."""
        authorize(actor, STAFF_MANAGE)
        return self._add(actor.ref, login=login, role=role)

    @transaction.atomic
    def grant_from_console(self, *, login: str, role: Role) -> Membership:
        """For ``manage.py grant_role``: the first owner has nobody to add
        them, so the server operator does. Audited as a system action."""
        return self._add(ActorRef.system("grant_role"), login=login, role=role)

    @transaction.atomic
    def change_role(self, actor: Actor, member_id: UUID, role: Role) -> Membership:
        authorize(actor, STAFF_MANAGE)
        member = self._locked(member_id)
        if member.role == role:
            raise NoChange("the member already has this role")
        self._check_owner_kept(member, role, MemberStatus(member.status))
        before = {"role": member.role}
        member.role = role
        member.save(update_fields=["role"])
        self._audit(actor.ref, "staff.role_changed", member, before, {"role": role})
        return member

    @transaction.atomic
    def set_status(
        self, actor: Actor, member_id: UUID, status: MemberStatus
    ) -> Membership:
        """Suspend or reactivate a member. Suspending ends their access at
        the next request; nothing is deleted."""
        authorize(actor, STAFF_MANAGE)
        member = self._locked(member_id)
        if member.status == status:
            raise NoChange(f"the member is already {status.value.lower()}")
        self._check_owner_kept(member, Role(member.role), status)
        before = {"status": member.status}
        member.status = status
        member.save(update_fields=["status"])
        self._audit(
            actor.ref, "staff.status_changed", member, before, {"status": status}
        )
        return member

    # --- helpers -----------------------------------------------------------

    def _add(self, by: ActorRef, *, login: str, role: Role) -> Membership:
        user = find_user(login)
        if user is None:
            raise NotFound("no user account with this email or phone")
        try:
            with transaction.atomic():
                member = Membership.objects.create(
                    user=user, role=role, created_at=self.clock.now()
                )
        except IntegrityError:
            raise AlreadyMember("this user is already a member") from None
        self._audit(by, "staff.member_added", member, None, {"role": role})
        return member

    def _locked(self, member_id: UUID) -> Membership:
        member = (
            Membership.objects.select_for_update().filter(public_id=member_id).first()
        )
        if member is None:
            raise NotFound("no such member")
        return member

    def _check_owner_kept(
        self, member: Membership, new_role: Role, new_status: MemberStatus
    ) -> None:
        # Lock every active owner so two concurrent demotions cannot both pass.
        owners = list(
            Membership.objects.select_for_update()
            .filter(role=Role.OWNER, status=MemberStatus.ACTIVE)
            .values_list("pk", flat=True)
        )
        check_keeps_an_owner(
            active_owners=len(owners),
            member_role=Role(member.role),
            member_status=MemberStatus(member.status),
            new_role=new_role,
            new_status=new_status,
        )

    def _audit(
        self,
        by: ActorRef,
        action: str,
        member: Membership,
        before: dict[str, Any] | None,
        after: dict[str, Any] | None,
    ) -> None:
        record_audit(
            actor=by,
            action=action,
            target_type="staff.membership",
            target_id=str(member.public_id),
            before=before,
            after=after,
            clock=self.clock,
        )
