from typing import Any

import pytest
from django.contrib.auth.models import Group

from accounts.models import User
from renten.rental.bookings.tests.conftest import World, build_world

PASSWORD = "correct horse battery"


def make_user(
    email: str, *roles: str, staff: bool = True, superuser: bool = False
) -> Any:
    # The legacy manager has no create_user; build the row directly.
    user = User(
        email=email,
        username=email.split("@")[0],
        phone="01700000000",
        is_staff=staff,
        is_superuser=superuser,
    )
    user.set_password(PASSWORD)
    user.save()
    for role in roles:
        group, _ = Group.objects.get_or_create(name=role)
        user.groups.add(group)
    return user


@pytest.fixture
def world(db: None) -> World:
    return build_world(vehicle_count=4)
