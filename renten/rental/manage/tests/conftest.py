from typing import Any

import pytest

from renten.rental.accounts.domain import Role
from renten.rental.accounts.services import StaffService
from renten.rental.accounts.tests.factories import make_account
from renten.rental.bookings.tests.conftest import World, build_world
from renten.shared.clock import SystemClock

PASSWORD = "correct horse battery"


def make_user(email: str, role: str | None = None, *, active: bool = True) -> Any:
    """A user account, with a staff membership in ``role`` if given."""
    user = make_account(email, password=PASSWORD, is_active=active)
    if role is not None:
        StaffService(SystemClock()).grant_from_console(login=email, role=Role(role))
    return user


@pytest.fixture
def world(db: None) -> World:
    return build_world(vehicle_count=4)
