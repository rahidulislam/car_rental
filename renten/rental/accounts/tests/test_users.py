"""The phone-based user model and phone-or-email sign-in (ADR-014)."""

import pytest
from django.contrib.auth import authenticate
from django.db import IntegrityError

from renten.rental.accounts.models import User
from renten.rental.accounts.selectors import find_user
from renten.rental.accounts.tests.factories import make_account
from renten.shared.phones import InvalidPhone

pytestmark = pytest.mark.django_db

PASSWORD = "x-long-password"


def test_create_user_stores_the_phone_in_e164_and_the_email_in_lower_case() -> None:
    user = User.objects.create_user("০১৭১১-২২৩৩৪৪", PASSWORD, email="A@Example.COM")
    assert user.phone == "+8801711223344"
    assert user.email == "a@example.com"
    assert user.preferred_language == "bn"
    assert not (user.is_staff or user.is_superuser)


def test_create_user_refuses_an_invalid_phone() -> None:
    with pytest.raises(InvalidPhone):
        User.objects.create_user("12345", PASSWORD)


def test_superuser_opens_the_admin() -> None:
    admin = User.objects.create_superuser("01711223344", PASSWORD)
    assert admin.is_staff and admin.is_superuser


def test_phone_is_unique() -> None:
    User.objects.create_user("01711223344", PASSWORD)
    with pytest.raises(IntegrityError):
        User.objects.create_user("+8801711223344", PASSWORD)


def test_email_is_optional_but_unique_ignoring_case() -> None:
    make_account()
    make_account()  # two accounts without email are fine
    make_account("one@example.com")
    with pytest.raises(IntegrityError):
        User(phone="+8801999999999", email="ONE@example.com").save()


def test_display_name_falls_back_to_email_then_phone() -> None:
    user = User.objects.create_user("01711223344", PASSWORD)
    assert user.get_full_name() == "+8801711223344"
    user.email = "a@example.com"
    assert user.get_full_name() == "a@example.com"
    user.name = "Rahim"
    assert user.get_full_name() == "Rahim"


def test_find_user_by_phone_in_any_form_or_email() -> None:
    user = User.objects.create_user("01711223344", PASSWORD, email="a@example.com")
    for login in ["01711223344", "+880 1711-223344", " A@EXAMPLE.com "]:
        assert find_user(login) == user
    for login in ["", "12345", "b@example.com", "01811223344"]:
        assert find_user(login) is None


def test_sign_in_with_phone_or_email() -> None:
    user = User.objects.create_user("01711223344", PASSWORD, email="a@example.com")
    assert authenticate(username="01711-223344", password=PASSWORD) == user
    assert authenticate(username="a@example.com", password=PASSWORD) == user
    assert authenticate(username="a@example.com", password="wrong") is None
    assert authenticate(username="nobody@example.com", password=PASSWORD) is None
    assert authenticate(username=None, password=PASSWORD) is None


def test_an_inactive_user_cannot_sign_in() -> None:
    User.objects.create_user("01711223344", PASSWORD, is_active=False)
    assert authenticate(username="01711223344", password=PASSWORD) is None
