from unittest import mock

import pytest
from django.core.management import CommandError, call_command

from renten.rental.accounts.models import Membership, User
from renten.rental.accounts.tests.factories import make_account

pytestmark = pytest.mark.django_db

PASSWORD = "a-long-enough-password"


def test_grant_role_makes_the_first_owner_by_email_or_phone() -> None:
    boss = make_account("boss@example.com")
    call_command("grant_role", "boss@example.com", "owner")
    assert Membership.objects.get().role == "owner"

    other = make_account()
    call_command("grant_role", other.phone.removeprefix("+88"), "manager")
    assert Membership.objects.get(user=other).role == "manager"
    assert Membership.objects.get(user=boss).role == "owner"


def test_grant_role_reports_an_unknown_login() -> None:
    with pytest.raises(CommandError, match="no user account"):
        call_command("grant_role", "nobody@example.com", "owner")


def test_create_user_makes_an_account_that_can_sign_in() -> None:
    with mock.patch("getpass.getpass", return_value=PASSWORD):
        call_command(
            "create_user", "Boss@Example.com", "--phone", "01811-223344", "--name", "B"
        )
    user = User.objects.get()
    assert user.phone == "+8801811223344"
    assert (user.email, user.name) == ("boss@example.com", "B")
    assert user.check_password(PASSWORD)


def test_create_user_without_a_phone() -> None:
    with mock.patch("getpass.getpass", return_value=PASSWORD):
        call_command("create_user", "solo@example.com")
    assert User.objects.get().phone == ""


def test_create_user_refuses_bad_input() -> None:
    with mock.patch("getpass.getpass", return_value=PASSWORD):
        with pytest.raises(CommandError, match="email"):
            call_command("create_user", "not-an-email")
        with pytest.raises(CommandError, match="Bangladeshi"):
            call_command("create_user", "a@example.com", "--phone", "12345")
        call_command("create_user", "a@example.com")
        with pytest.raises(CommandError, match="exists"):
            call_command("create_user", "A@example.com")
    with mock.patch("getpass.getpass", side_effect=[PASSWORD, "different"]):
        with pytest.raises(CommandError, match="do not match"):
            call_command("create_user", "b@example.com")
