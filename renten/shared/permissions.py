"""Permission codes and ``authorize()``, called first in every service method.

Roles are data: the accounts context stores each role's permission set and
builds the actor. ``DEFAULT_ROLE_PERMISSIONS`` is the starting matrix from
the system design (Security and RBAC); conditional rules such as a manager's
refund limit belong to the service that applies them.
"""

from __future__ import annotations

from typing import Protocol

from renten.shared.actors import ActorRef
from renten.shared.errors import DomainError

BOOKINGS_VIEW = "bookings.view"
BOOKINGS_VIEW_OWN = "bookings.view_own"
BOOKINGS_CREATE = "bookings.create"
BOOKINGS_HOLD_ONLINE = "bookings.hold_online"  # hold a car until paid online
BOOKINGS_HANDOVER = "bookings.handover"  # pickup and return checks
BOOKINGS_REFUND = "bookings.refund"
FLEET_MANAGE = "fleet.manage"
PRICING_MANAGE = "pricing.manage"
CUSTOMERS_REVIEW_KYC = "customers.review_kyc"
REPORTS_VIEW = "reports.view"
CONTENT_MANAGE = "content.manage"
PAYMENTS_COLLECT = "payments.collect"  # start an online payment for a booking
PAYMENTS_MANAGE_CREDENTIALS = "payments.manage_credentials"
DOMAINS_MANAGE = "domains.manage"
BILLING_MANAGE = "billing.manage"
STAFF_MANAGE = "staff.manage"

PERMISSIONS: frozenset[str] = frozenset(
    {
        BOOKINGS_VIEW,
        BOOKINGS_VIEW_OWN,
        BOOKINGS_CREATE,
        BOOKINGS_HOLD_ONLINE,
        BOOKINGS_HANDOVER,
        BOOKINGS_REFUND,
        FLEET_MANAGE,
        PRICING_MANAGE,
        CUSTOMERS_REVIEW_KYC,
        REPORTS_VIEW,
        CONTENT_MANAGE,
        PAYMENTS_COLLECT,
        PAYMENTS_MANAGE_CREDENTIALS,
        DOMAINS_MANAGE,
        BILLING_MANAGE,
        STAFF_MANAGE,
    }
)

_STAFF = frozenset(
    {
        BOOKINGS_VIEW,
        BOOKINGS_CREATE,
        BOOKINGS_HOLD_ONLINE,
        BOOKINGS_HANDOVER,
        CUSTOMERS_REVIEW_KYC,
        PAYMENTS_COLLECT,
    }
)
_MANAGER = _STAFF | {
    BOOKINGS_REFUND,
    FLEET_MANAGE,
    PRICING_MANAGE,
    REPORTS_VIEW,
    CONTENT_MANAGE,
}

DEFAULT_ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    "owner": PERMISSIONS,
    "manager": _MANAGER,
    "staff": _STAFF,
    "editor": frozenset({CONTENT_MANAGE}),
    "chauffeur": frozenset({BOOKINGS_VIEW_OWN}),
}

# A visitor booking on the public site without an account (guest checkout,
# owner 2026-12-12): may hold a car and pay for that hold, nothing else.
ONLINE_GUEST_PERMISSIONS: frozenset[str] = frozenset(
    {BOOKINGS_HOLD_ONLINE, PAYMENTS_COLLECT}
)


class Actor(Protocol):
    """Anyone a service acts for. Built by the accounts context.

    ``permissions`` decides what it may do; ``ref`` names it in audit entries.
    """

    @property
    def permissions(self) -> frozenset[str]: ...

    @property
    def ref(self) -> ActorRef: ...


class UnknownPermission(ValueError):
    """A permission code that is not in ``PERMISSIONS``: a programming error."""


class PermissionDenied(DomainError):
    def __init__(self, permission: str) -> None:
        super().__init__(f"missing permission {permission!r}")
        self.permission = permission


def authorize(actor: Actor | None, permission: str) -> None:
    """Raise unless ``actor`` holds ``permission``. Denies by default."""
    if permission not in PERMISSIONS:
        raise UnknownPermission(permission)
    if actor is None or permission not in actor.permissions:
        raise PermissionDenied(permission)
