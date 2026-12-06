"""Staff roles and membership rules. Pure Python: no Django imports.

Roles are fixed in Phase 1 (owner decision, docs/decisions.md 2026-12-05);
each maps to a permission set in ``shared.permissions``. Custom roles per
company can come later, by plan.
"""

from __future__ import annotations

from enum import StrEnum

from renten.shared.errors import DomainError
from renten.shared.permissions import DEFAULT_ROLE_PERMISSIONS


class Role(StrEnum):
    OWNER = "owner"
    MANAGER = "manager"
    STAFF = "staff"
    EDITOR = "editor"
    CHAUFFEUR = "chauffeur"


class MemberStatus(StrEnum):
    ACTIVE = "ACTIVE"
    SUSPENDED = "SUSPENDED"


def permissions_for(role: Role) -> frozenset[str]:
    return DEFAULT_ROLE_PERMISSIONS[role.value]


class Language(StrEnum):
    """Interface language a user prefers (Bangla first)."""

    BN = "bn"
    EN = "en"


class LastOwner(DomainError):
    """The company must keep at least one active owner."""


class AlreadyMember(DomainError):
    pass


class NoChange(DomainError):
    pass


def check_keeps_an_owner(
    *,
    active_owners: int,
    member_role: Role,
    member_status: MemberStatus,
    new_role: Role,
    new_status: MemberStatus,
) -> None:
    """Refuse a change that would leave no active owner."""
    was_active_owner = (
        member_role is Role.OWNER and member_status is MemberStatus.ACTIVE
    )
    stays_active_owner = new_role is Role.OWNER and new_status is MemberStatus.ACTIVE
    if was_active_owner and not stays_active_owner and active_owners <= 1:
        raise LastOwner("the company needs at least one active owner")
