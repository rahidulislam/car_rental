from dataclasses import dataclass

import pytest

from renten.shared import permissions as p
from renten.shared.permissions import (
    DEFAULT_ROLE_PERMISSIONS,
    PERMISSIONS,
    PermissionDenied,
    UnknownPermission,
    authorize,
)


@dataclass(frozen=True)
class StubActor:
    permissions: frozenset[str]


def test_actor_with_the_permission_is_allowed() -> None:
    authorize(StubActor(frozenset({p.BOOKINGS_REFUND})), p.BOOKINGS_REFUND)


def test_actor_without_the_permission_is_denied() -> None:
    with pytest.raises(PermissionDenied) as denied:
        authorize(StubActor(frozenset({p.BOOKINGS_VIEW})), p.BOOKINGS_REFUND)

    assert denied.value.permission == p.BOOKINGS_REFUND


def test_no_actor_is_denied() -> None:
    with pytest.raises(PermissionDenied):
        authorize(None, p.BOOKINGS_VIEW)


def test_unknown_permission_fails_even_for_the_owner() -> None:
    owner = StubActor(DEFAULT_ROLE_PERMISSIONS["owner"])

    with pytest.raises(UnknownPermission):
        authorize(owner, "bookings.refnud")


def test_default_roles_use_only_known_permissions() -> None:
    for role, granted in DEFAULT_ROLE_PERMISSIONS.items():
        assert granted <= PERMISSIONS, role


# The permission matrix in docs/system-design.md (Security and RBAC).
@pytest.mark.parametrize(
    ("role", "allowed", "denied"),
    [
        ("owner", PERMISSIONS, frozenset()),
        (
            "manager",
            {p.BOOKINGS_REFUND, p.FLEET_MANAGE, p.REPORTS_VIEW, p.CONTENT_MANAGE},
            {p.PAYMENTS_MANAGE_CREDENTIALS, p.DOMAINS_MANAGE, p.STAFF_MANAGE},
        ),
        (
            "staff",
            {p.BOOKINGS_CREATE, p.BOOKINGS_HANDOVER, p.CUSTOMERS_REVIEW_KYC},
            {p.BOOKINGS_REFUND, p.PRICING_MANAGE, p.REPORTS_VIEW},
        ),
        ("editor", {p.CONTENT_MANAGE}, {p.BOOKINGS_VIEW, p.FLEET_MANAGE}),
        ("chauffeur", {p.BOOKINGS_VIEW_OWN}, {p.BOOKINGS_VIEW, p.BOOKINGS_CREATE}),
    ],
)
def test_default_roles_match_the_design_matrix(
    role: str, allowed: frozenset[str], denied: frozenset[str]
) -> None:
    actor = StubActor(DEFAULT_ROLE_PERMISSIONS[role])

    for permission in allowed:
        authorize(actor, permission)
    for permission in denied:
        with pytest.raises(PermissionDenied):
            authorize(actor, permission)
