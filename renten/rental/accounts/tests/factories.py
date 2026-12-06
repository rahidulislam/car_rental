"""Test accounts with unique phone numbers."""

from __future__ import annotations

from itertools import count
from typing import Any

from renten.rental.accounts.models import User

_numbers = count(1)


def next_phone() -> str:
    """A fresh valid Bangladeshi mobile number, ``017xxxxxxxx``."""
    return f"017{next(_numbers):08d}"


def make_account(
    email: str = "", *, password: str = "x-long-password", **extra: Any
) -> User:
    return User.objects.create_user(next_phone(), password, email=email, **extra)
