from typing import Any

import pytest

from accounts.models import User
from renten.rental.bookings.tests.conftest import World, build_world
from renten.rental.staff.domain import Role
from renten.rental.staff.services import StaffService
from renten.shared.clock import SystemClock

PASSWORD = "correct horse battery"


def make_user(email: str, role: str | None = None, *, active: bool = True) -> Any:
    """A user account, with a staff membership in ``role`` if given."""
    # The legacy manager has no create_user; build the row directly.
    user = User(
        email=email,
        username=email.split("@")[0],
        phone="01700000000",
        is_active=active,
    )
    user.set_password(PASSWORD)
    user.save()
    if role is not None:
        StaffService(SystemClock()).grant_from_console(email=email, role=Role(role))
    return user


@pytest.fixture
def world(db: None) -> World:
    return build_world(vehicle_count=4)
