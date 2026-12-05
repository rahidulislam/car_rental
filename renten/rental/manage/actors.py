"""The signed-in staff member as a service ``Actor``.

Phase 1 has no accounts context yet, so roles come from Django groups named
after the roles in ``DEFAULT_ROLE_PERMISSIONS`` ("owner", "manager",
"staff"). A superuser acts as the owner. A user needs ``is_staff`` and at
least one role to open ``/manage/``. The accounts context replaces this
module when it stores roles as data (see docs/decisions.md, 2026-12-05).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from renten.shared.actors import ActorKind, ActorRef
from renten.shared.permissions import DEFAULT_ROLE_PERMISSIONS

DASHBOARD_ROLES = ("owner", "manager", "staff")


@dataclass(frozen=True, slots=True)
class StaffActor:
    permissions: frozenset[str]
    ref: ActorRef
    roles: tuple[str, ...]

    def can(self, permission: str) -> bool:
        return permission in self.permissions


def staff_actor(user: Any) -> StaffActor | None:
    """The actor for ``user``, or ``None`` if they may not use the dashboard."""
    if not (user.is_authenticated and user.is_active and user.is_staff):
        return None
    if user.is_superuser:
        roles: tuple[str, ...] = ("owner",)
    else:
        names = set(user.groups.values_list("name", flat=True))
        roles = tuple(role for role in DASHBOARD_ROLES if role in names)
    if not roles:
        return None
    permissions = frozenset().union(*(DEFAULT_ROLE_PERMISSIONS[r] for r in roles))
    label = user.get_full_name() if hasattr(user, "get_full_name") else ""
    ref = ActorRef(ActorKind.USER, str(user.pk), label or str(user))
    return StaffActor(permissions=permissions, ref=ref, roles=roles)
