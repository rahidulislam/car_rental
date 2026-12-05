import pytest
from django.contrib.auth.models import AnonymousUser

from renten.rental.manage.actors import staff_actor
from renten.rental.manage.tests.conftest import make_user
from renten.shared.actors import ActorKind
from renten.shared.permissions import DEFAULT_ROLE_PERMISSIONS, PERMISSIONS

pytestmark = pytest.mark.django_db


def test_a_superuser_acts_as_the_owner() -> None:
    actor = staff_actor(make_user("boss@example.com", superuser=True))
    assert actor is not None
    assert actor.roles == ("owner",)
    assert actor.permissions == PERMISSIONS


def test_roles_come_from_groups_and_their_permissions_add_up() -> None:
    user = make_user("ana@example.com", "staff", "manager")
    actor = staff_actor(user)
    assert actor is not None
    assert actor.roles == ("manager", "staff")
    assert actor.permissions == DEFAULT_ROLE_PERMISSIONS["manager"]
    assert actor.ref.kind == ActorKind.USER
    assert actor.ref.id == str(user.pk)


def test_groups_that_are_not_dashboard_roles_are_ignored() -> None:
    assert staff_actor(make_user("ed@example.com", "editor")) is None


@pytest.mark.parametrize(
    "user_kwargs",
    [{"staff": False}, {}],
    ids=["not staff", "no role"],
)
def test_users_without_staff_flag_or_role_get_no_actor(
    user_kwargs: dict[str, bool],
) -> None:
    roles = ("staff",) if user_kwargs.get("staff") is False else ()
    user = make_user("x@example.com", *roles, **user_kwargs)
    assert staff_actor(user) is None


def test_inactive_and_anonymous_users_get_no_actor() -> None:
    user = make_user("gone@example.com", "staff")
    user.is_active = False
    assert staff_actor(user) is None
    assert staff_actor(AnonymousUser()) is None
