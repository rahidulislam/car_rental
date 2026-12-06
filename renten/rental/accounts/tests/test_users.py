"""The email-first user model and email-or-phone sign-in (ADR-014)."""

import pytest
from django.contrib.auth import authenticate
from django.db import IntegrityError

from renten.rental.accounts.models import User
from renten.rental.accounts.selectors import find_user
from renten.rental.accounts.tests.factories import make_account
from renten.shared.phones import InvalidPhone

pytestmark = pytest.mark.django_db

PASSWORD = "x-long-password"


def test_create_user_lowercases_the_email_and_stores_the_phone_in_e164() -> None:
    user = User.objects.create_user(" A@Example.COM ", PASSWORD, phone="০১৭১১-২২৩৩৪৪")
    assert user.email == "a@example.com"
    assert user.phone == "+8801711223344"
    assert user.preferred_language == "bn"
    assert not (user.is_staff or user.is_superuser)


def test_phone_is_optional() -> None:
    user = User.objects.create_user("a@example.com", PASSWORD)
    assert user.phone == ""


def test_email_is_required() -> None:
    with pytest.raises(ValueError):
        User.objects.create_user("  ", PASSWORD)
    with pytest.raises(IntegrityError):
        User(phone="+8801711223344").save()


def test_create_user_refuses_an_invalid_phone() -> None:
    with pytest.raises(InvalidPhone):
        User.objects.create_user("a@example.com", PASSWORD, phone="12345")


def test_superuser_opens_the_admin() -> None:
    admin = User.objects.create_superuser("admin@example.com", PASSWORD)
    assert admin.is_staff and admin.is_superuser


def test_email_is_unique_ignoring_case() -> None:
    User.objects.create_user("one@example.com", PASSWORD)
    with pytest.raises(IntegrityError):
        User(email="ONE@example.com").save()


def test_phone_is_unique_when_set() -> None:
    make_account(phone="")
    make_account(phone="")  # many accounts without a phone are fine
    User.objects.create_user("a@example.com", PASSWORD, phone="01711223344")
    with pytest.raises(IntegrityError):
        User.objects.create_user("b@example.com", PASSWORD, phone="+8801711223344")


def test_display_name_falls_back_to_email() -> None:
    user = User.objects.create_user("a@example.com", PASSWORD)
    assert user.get_full_name() == "a@example.com"
    user.name = "Rahim"
    assert user.get_full_name() == "Rahim"


def test_find_user_by_email_or_phone_in_any_form() -> None:
    user = User.objects.create_user("a@example.com", PASSWORD, phone="01711223344")
    for login in [" A@EXAMPLE.com ", "01711223344", "+880 1711-223344"]:
        assert find_user(login) == user
    for login in ["", "12345", "b@example.com", "01811223344"]:
        assert find_user(login) is None


def test_sign_in_with_email_or_phone() -> None:
    user = User.objects.create_user("a@example.com", PASSWORD, phone="01711223344")
    assert authenticate(username="a@example.com", password=PASSWORD) == user
    assert authenticate(username="01711-223344", password=PASSWORD) == user
    assert authenticate(username="a@example.com", password="wrong") is None
    assert authenticate(username="nobody@example.com", password=PASSWORD) is None
    assert authenticate(username=None, password=PASSWORD) is None


def test_an_inactive_user_cannot_sign_in() -> None:
    User.objects.create_user("a@example.com", PASSWORD, is_active=False)
    assert authenticate(username="a@example.com", password=PASSWORD) is None
