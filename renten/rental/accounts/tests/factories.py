"""Test accounts with unique emails and phone numbers."""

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
    """An account; a unique email and phone are made up when not given."""
    n = next(_numbers)
    extra.setdefault("phone", f"017{n:08d}")
    return User.objects.create_user(email or f"user{n}@example.test", password, **extra)
